"""Inventory application service with pessimistic locking and append-only ledger."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.common.exceptions import (
    ConflictError,
    InsufficientInventoryError,
    InvalidInventoryAdjustmentError,
    InventoryLotNotFoundError,
    NotFoundError,
    ProductNotFoundError,
    ValidationError,
    WarehouseNotFoundError,
)
from app.common.pagination import PageSpec
from app.core.logging import get_logger
from app.db.uow import SQLAlchemyUnitOfWork
from app.models.enums import ReservationStatus
from app.models.warehouse import (
    InventoryAdjustmentItems,
    InventoryAdjustments,
    InventoryLots,
    StockBalances,
    StockHolds,
    StockLedger,
    StockReservations,
    StockTransferItems,
    StockTransfers,
)
from app.modules.inventory.repositories import (
    InventoryLotRow,
    InventoryRepository,
    InventorySummaryRow,
    LocationRow,
)
from app.modules.inventory.schemas import (
    ExpireReservationsRequest,
    ExpireReservationsResponse,
    InventoryAdjustmentRequest,
    InventoryAdjustmentResponse,
    InventoryHoldRequest,
    InventoryHoldResponse,
    InventoryListFilters,
    InventoryListResponse,
    InventoryLotCreateRequest,
    InventoryLotListResponse,
    InventoryLotResponse,
    InventoryMessageResponse,
    InventoryRelocationRequest,
    InventoryReservationRequest,
    InventoryReservationResponse,
    InventorySummaryResponse,
    ProductInventoryResponse,
    ProductLocationListResponse,
    ProductLocationResponse,
    StockTransferCreateRequest,
    StockTransferItemResponse,
    StockTransferReceiveRequest,
    StockTransferResponse,
)
from app.utils.datetime_utils import utc_now

logger = get_logger(__name__)
ZERO = Decimal("0")


class InventoryService:
    """Coordinate lot, balance, reservation, hold, relocation and transfer workflows.

    Every quantity mutation locks affected stock-balance rows with
    ``SELECT FOR UPDATE``. Ledger rows are append-only and carry a unique
    idempotency key. Lock acquisition is deterministic where multiple balances
    are touched to reduce deadlock risk.
    """

    def __init__(self, *, uow: SQLAlchemyUnitOfWork, expiring_soon_days: int = 90) -> None:
        self._uow = uow
        self._expiring_soon_days = expiring_soon_days

    async def create_lot(
        self, *, payload: InventoryLotCreateRequest, actor_user_id: uuid.UUID | None
    ) -> InventoryLotResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            if await repository.ledger_exists(payload.idempotency_key):
                raise ConflictError("The idempotency key has already been used.", code="IDEMPOTENCY_KEY_REUSED")
            await self._validate_location(repository, payload.warehouse_id, payload.bin_id)
            if not await repository.product_exists(payload.product_id):
                raise ProductNotFoundError()
            if payload.variant_id and not await repository.variant_matches(payload.variant_id, payload.product_id):
                raise ValidationError("The variant does not belong to the product.", code="INVALID_PRODUCT_VARIANT")
            if await repository.find_lot(
                warehouse_id=payload.warehouse_id,
                product_id=payload.product_id,
                variant_id=payload.variant_id,
                batch_number=payload.batch_number,
                expires_at=payload.expires_at,
            ):
                raise ConflictError("An inventory lot with this batch and expiry already exists.", code="INVENTORY_LOT_ALREADY_EXISTS")
            lot = InventoryLots(
                warehouse_id=payload.warehouse_id,
                product_id=payload.product_id,
                variant_id=payload.variant_id,
                supplier_id=payload.supplier_id,
                goods_receipt_item_id=payload.goods_receipt_item_id,
                batch_number=payload.batch_number,
                manufactured_at=payload.manufactured_at,
                expires_at=payload.expires_at,
                purchase_cost=payload.purchase_cost,
                mrp=payload.mrp,
                quality_status=payload.quality_status,
                recall_status=payload.recall_status,
                received_at=payload.received_at or utc_now(),
                created_by=actor,
                updated_by=actor,
            )
            repository.add(lot)
            await self._uow.flush()
            balance = StockBalances(
                warehouse_id=payload.warehouse_id,
                bin_id=payload.bin_id,
                lot_id=lot.id,
                on_hand_qty=payload.initial_quantity,
                reserved_qty=ZERO,
                damaged_qty=ZERO,
                quarantined_qty=ZERO,
                created_by=actor,
                updated_by=actor,
            )
            repository.add(balance)
            if payload.initial_quantity > 0:
                repository.add(
                    StockLedger(
                        warehouse_id=payload.warehouse_id,
                        bin_id=payload.bin_id,
                        lot_id=lot.id,
                        movement_type="receipt",
                        quantity=payload.initial_quantity,
                        reference_type="inventory_lot",
                        reference_id=lot.id,
                        idempotency_key=payload.idempotency_key,
                        actor_user_id=actor,
                        notes="Initial lot receipt",
                    )
                )
            await self._uow.flush()
            row = await self._lot_row(repository, lot.id, balance.id)
            response = self._lot_response(row)
        logger.info("Inventory lot created", extra={"event": "inventory.created", "product_id": str(payload.product_id), "warehouse_id": str(payload.warehouse_id), "lot_id": str(response.id)})
        return response

    async def adjust(
        self, *, payload: InventoryAdjustmentRequest, actor_user_id: uuid.UUID | None
    ) -> InventoryAdjustmentResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            if await repository.ledger_exists(payload.idempotency_key):
                raise ConflictError("The idempotency key has already been used.", code="IDEMPOTENCY_KEY_REUSED")
            lot = await repository.get_lot(payload.lot_id, for_update=True)
            if lot is None:
                raise InventoryLotNotFoundError()
            await self._validate_location(repository, payload.warehouse_id, payload.bin_id)
            if lot.warehouse_id != payload.warehouse_id:
                raise InvalidInventoryAdjustmentError("The lot does not belong to the warehouse.")
            balance = await repository.get_balance(
                warehouse_id=payload.warehouse_id,
                bin_id=payload.bin_id,
                lot_id=payload.lot_id,
                for_update=True,
            )
            if balance is None:
                if payload.quantity_delta < 0:
                    raise InsufficientInventoryError()
                balance = StockBalances(
                    warehouse_id=payload.warehouse_id,
                    bin_id=payload.bin_id,
                    lot_id=payload.lot_id,
                    on_hand_qty=ZERO,
                    reserved_qty=ZERO,
                    damaged_qty=ZERO,
                    quarantined_qty=ZERO,
                    created_by=actor,
                    updated_by=actor,
                )
                repository.add(balance)
                await self._uow.flush()
            previous = balance.on_hand_qty
            new_quantity = previous + payload.quantity_delta
            held = await repository.active_hold_quantity(lot_id=lot.id, bin_id=balance.bin_id)
            allocated = balance.reserved_qty + balance.damaged_qty + balance.quarantined_qty + held
            if new_quantity < 0 or new_quantity < allocated:
                raise InsufficientInventoryError(
                    details={
                        "onHandQuantity": str(previous),
                        "allocatedQuantity": str(allocated),
                        "requestedDelta": str(payload.quantity_delta),
                    }
                )
            balance.on_hand_qty = new_quantity
            balance.updated_by = actor
            adjustment = InventoryAdjustments(
                adjustment_number=f"ADJ-{uuid.uuid4().hex[:20].upper()}",
                warehouse_id=payload.warehouse_id,
                reason_code=payload.reason_code,
                status="posted",
                requested_by_user_id=actor,
                approved_by_user_id=actor,
                posted_at=utc_now(),
                created_by=actor,
                updated_by=actor,
            )
            repository.add(adjustment)
            await self._uow.flush()
            repository.add_all([
                InventoryAdjustmentItems(
                    adjustment_id=adjustment.id,
                    bin_id=payload.bin_id,
                    lot_id=payload.lot_id,
                    quantity_delta=payload.quantity_delta,
                    notes=payload.notes,
                    created_by=actor,
                    updated_by=actor,
                ),
                StockLedger(
                    warehouse_id=payload.warehouse_id,
                    bin_id=payload.bin_id,
                    lot_id=payload.lot_id,
                    movement_type="adjustment",
                    quantity=payload.quantity_delta,
                    reference_type="inventory_adjustment",
                    reference_id=adjustment.id,
                    idempotency_key=payload.idempotency_key,
                    actor_user_id=actor,
                    notes=payload.notes,
                ),
            ])
            await self._uow.flush()
            response = InventoryAdjustmentResponse(
                adjustment_id=adjustment.id,
                adjustment_number=adjustment.adjustment_number,
                stock_balance_id=balance.id,
                previous_on_hand_quantity=previous,
                current_on_hand_quantity=balance.on_hand_qty,
                quantity_delta=payload.quantity_delta,
                row_version=balance.row_version,
            )
        logger.info("Inventory adjusted", extra={"event": "inventory.adjusted", "warehouse_id": str(payload.warehouse_id), "lot_id": str(payload.lot_id), "quantity_delta": str(payload.quantity_delta)})
        return response

    async def reserve(
        self, *, payload: InventoryReservationRequest, actor_user_id: uuid.UUID | None
    ) -> InventoryReservationResponse:
        actor = self._require_actor(actor_user_id)
        if payload.expires_at <= datetime.now(UTC):
            raise ValidationError("expiresAt must be in the future.")
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            if await repository.reservation_number_exists(payload.reservation_number):
                raise ConflictError("The reservation number already exists.", code="RESERVATION_ALREADY_EXISTS")
            lot = await repository.get_lot(payload.lot_id, for_update=True)
            if lot is None:
                raise InventoryLotNotFoundError()
            self._assert_sellable_lot(lot)
            if lot.warehouse_id != payload.warehouse_id:
                raise ValidationError("The lot does not belong to the warehouse.")
            await self._validate_location(
                repository, payload.warehouse_id, payload.bin_id
            )
            balance = await repository.get_balance(
                warehouse_id=payload.warehouse_id,
                bin_id=payload.bin_id,
                lot_id=payload.lot_id,
                for_update=True,
            )
            if balance is None:
                raise InsufficientInventoryError()
            held = await repository.active_hold_quantity(lot_id=payload.lot_id, bin_id=payload.bin_id)
            available = self._available(balance, held)
            if payload.quantity > available:
                raise InsufficientInventoryError(details={"availableQuantity": str(available)})
            balance.reserved_qty += payload.quantity
            balance.updated_by = actor
            reservation = StockReservations(
                reservation_number=payload.reservation_number,
                order_id=payload.order_id,
                order_item_id=payload.order_item_id,
                warehouse_id=payload.warehouse_id,
                bin_id=payload.bin_id,
                lot_id=payload.lot_id,
                quantity=payload.quantity,
                status=ReservationStatus.ACTIVE,
                expires_at=payload.expires_at,
                created_by=actor,
                updated_by=actor,
            )
            repository.add(reservation)
            await self._uow.flush()
            return self._reservation_response(reservation)

    async def expire_reservations(
        self, *, payload: ExpireReservationsRequest, actor_user_id: uuid.UUID | None
    ) -> ExpireReservationsResponse:
        """Release expired reservations claimed with ``SKIP LOCKED``.

        The endpoint is intended for a scheduled gateway or platform job. Each
        reservation and its balance are changed in the same transaction, so
        reserved quantities cannot drift from reservation status.
        """
        actor = self._require_actor(actor_user_id)
        expired_ids: list[uuid.UUID] = []
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            reservations = await repository.expired_active_reservations(limit=payload.limit)
            for reservation in reservations:
                if reservation.bin_id is None:
                    raise InvalidInventoryAdjustmentError(
                        "An expired reservation has no source bin.",
                        details={"reservationId": str(reservation.id)},
                    )
                balance = await repository.get_balance(
                    warehouse_id=reservation.warehouse_id,
                    bin_id=reservation.bin_id,
                    lot_id=reservation.lot_id,
                    for_update=True,
                )
                if balance is None or balance.reserved_qty < reservation.quantity:
                    raise InvalidInventoryAdjustmentError(
                        "Reserved stock is inconsistent with an expired reservation.",
                        details={"reservationId": str(reservation.id)},
                    )
                balance.reserved_qty -= reservation.quantity
                balance.updated_by = actor
                reservation.status = ReservationStatus.EXPIRED
                reservation.released_at = utc_now()
                reservation.updated_by = actor
                expired_ids.append(reservation.id)
            await self._uow.flush()
        return ExpireReservationsResponse(
            expired_count=len(expired_ids),
            reservation_ids=expired_ids,
        )

    async def release_reservation(
        self, *, reservation_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> InventoryReservationResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            reservation = await repository.get_reservation(reservation_id, for_update=True)
            if reservation is None:
                raise NotFoundError("The stock reservation was not found.")
            if reservation.status != ReservationStatus.ACTIVE:
                raise ConflictError("Only active reservations can be released.")
            if reservation.bin_id is None:
                raise InvalidInventoryAdjustmentError("The reservation has no source bin.")
            balance = await repository.get_balance(
                warehouse_id=reservation.warehouse_id,
                bin_id=reservation.bin_id,
                lot_id=reservation.lot_id,
                for_update=True,
            )
            if balance is None or balance.reserved_qty < reservation.quantity:
                raise InvalidInventoryAdjustmentError("Reserved stock is inconsistent with the reservation.")
            balance.reserved_qty -= reservation.quantity
            balance.updated_by = actor
            reservation.status = ReservationStatus.RELEASED
            reservation.released_at = utc_now()
            reservation.updated_by = actor
            await self._uow.flush()
            return self._reservation_response(reservation)

    async def commit_reservation(
        self, *, reservation_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> InventoryReservationResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            reservation = await repository.get_reservation(reservation_id, for_update=True)
            if reservation is None:
                raise NotFoundError("The stock reservation was not found.")
            if reservation.status != ReservationStatus.ACTIVE:
                raise ConflictError("Only active reservations can be committed.")
            if reservation.expires_at <= datetime.now(UTC):
                raise ConflictError(
                    "The stock reservation has expired.",
                    code="RESERVATION_EXPIRED",
                )
            if reservation.bin_id is None:
                raise InvalidInventoryAdjustmentError("The reservation has no source bin.")
            lot = await repository.get_lot(reservation.lot_id, for_update=True)
            if lot is None:
                raise InventoryLotNotFoundError()
            self._assert_sellable_lot(lot)
            balance = await repository.get_balance(
                warehouse_id=reservation.warehouse_id,
                bin_id=reservation.bin_id,
                lot_id=reservation.lot_id,
                for_update=True,
            )
            if balance is None or balance.reserved_qty < reservation.quantity or balance.on_hand_qty < reservation.quantity:
                raise InsufficientInventoryError()
            balance.reserved_qty -= reservation.quantity
            balance.on_hand_qty -= reservation.quantity
            balance.updated_by = actor
            reservation.status = ReservationStatus.COMMITTED
            reservation.committed_at = utc_now()
            reservation.updated_by = actor
            key = f"reservation:{reservation.id}:commit"
            if await repository.ledger_exists(key):
                raise ConflictError("The reservation has already produced a stock movement.", code="IDEMPOTENCY_KEY_REUSED")
            repository.add(
                StockLedger(
                    warehouse_id=reservation.warehouse_id,
                    bin_id=reservation.bin_id,
                    lot_id=reservation.lot_id,
                    movement_type="reservation_commit",
                    quantity=-reservation.quantity,
                    reference_type="stock_reservation",
                    reference_id=reservation.id,
                    idempotency_key=key,
                    actor_user_id=actor,
                )
            )
            await self._uow.flush()
            return self._reservation_response(reservation)

    async def create_hold(
        self, *, payload: InventoryHoldRequest, actor_user_id: uuid.UUID | None
    ) -> InventoryHoldResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            lot = await repository.get_lot(payload.lot_id)
            if lot is None:
                raise InventoryLotNotFoundError()
            if lot.warehouse_id != payload.warehouse_id:
                raise ValidationError("The lot does not belong to the warehouse.")
            await self._validate_location(
                repository, payload.warehouse_id, payload.bin_id
            )
            balance = await repository.get_balance(
                warehouse_id=payload.warehouse_id,
                bin_id=payload.bin_id,
                lot_id=payload.lot_id,
                for_update=True,
            )
            if balance is None:
                raise InsufficientInventoryError()
            held = await repository.active_hold_quantity(lot_id=payload.lot_id, bin_id=payload.bin_id)
            if payload.quantity > self._available(balance, held):
                raise InsufficientInventoryError()
            entity = StockHolds(
                warehouse_id=payload.warehouse_id,
                bin_id=payload.bin_id,
                lot_id=payload.lot_id,
                quantity=payload.quantity,
                reason_code=payload.reason_code,
                status="active",
                created_by=actor,
                updated_by=actor,
            )
            repository.add(entity)
            await self._uow.flush()
            return InventoryHoldResponse(id=entity.id, status=entity.status, quantity=entity.quantity, reason_code=entity.reason_code)

    async def release_hold(self, *, hold_id: uuid.UUID, actor_user_id: uuid.UUID | None) -> InventoryHoldResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            hold = await repository.get_hold(hold_id, for_update=True)
            if hold is None:
                raise NotFoundError("The stock hold was not found.")
            if hold.status != "active":
                raise ConflictError("Only active stock holds can be released.")
            hold.status = "released"
            hold.released_at = utc_now()
            hold.released_by_user_id = actor
            hold.updated_by = actor
            await self._uow.flush()
            return InventoryHoldResponse(id=hold.id, status=hold.status, quantity=hold.quantity, reason_code=hold.reason_code)

    async def relocate(
        self, *, payload: InventoryRelocationRequest, actor_user_id: uuid.UUID | None
    ) -> InventoryMessageResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            if await repository.ledger_exists(f"{payload.idempotency_key}:out") or await repository.ledger_exists(f"{payload.idempotency_key}:in"):
                raise ConflictError("The idempotency key has already been used.", code="IDEMPOTENCY_KEY_REUSED")
            lot = await repository.get_lot(payload.lot_id)
            if lot is None:
                raise InventoryLotNotFoundError()
            if lot.warehouse_id != payload.warehouse_id:
                raise ValidationError("The lot does not belong to the warehouse.")
            await self._validate_location(repository, payload.warehouse_id, payload.source_bin_id)
            await self._validate_location(repository, payload.warehouse_id, payload.destination_bin_id)
            balances: dict[uuid.UUID, StockBalances | None] = {}
            for bin_id in sorted([payload.source_bin_id, payload.destination_bin_id], key=str):
                balances[bin_id] = await repository.get_balance(
                    warehouse_id=payload.warehouse_id, bin_id=bin_id, lot_id=payload.lot_id, for_update=True
                )
            source = balances[payload.source_bin_id]
            if source is None:
                raise InsufficientInventoryError()
            held = await repository.active_hold_quantity(lot_id=payload.lot_id, bin_id=payload.source_bin_id)
            if payload.quantity > self._available(source, held):
                raise InsufficientInventoryError()
            destination = balances[payload.destination_bin_id]
            if destination is None:
                destination = StockBalances(
                    warehouse_id=payload.warehouse_id,
                    bin_id=payload.destination_bin_id,
                    lot_id=payload.lot_id,
                    on_hand_qty=ZERO,
                    reserved_qty=ZERO,
                    damaged_qty=ZERO,
                    quarantined_qty=ZERO,
                    created_by=actor,
                    updated_by=actor,
                )
                repository.add(destination)
            source.on_hand_qty -= payload.quantity
            source.updated_by = actor
            destination.on_hand_qty += payload.quantity
            destination.updated_by = actor
            repository.add_all([
                StockLedger(
                    warehouse_id=payload.warehouse_id,
                    bin_id=payload.source_bin_id,
                    lot_id=payload.lot_id,
                    movement_type="bin_transfer_out",
                    quantity=-payload.quantity,
                    reference_type="bin_relocation",
                    reference_id=payload.reference_id,
                    idempotency_key=f"{payload.idempotency_key}:out",
                    actor_user_id=actor,
                ),
                StockLedger(
                    warehouse_id=payload.warehouse_id,
                    bin_id=payload.destination_bin_id,
                    lot_id=payload.lot_id,
                    movement_type="bin_transfer_in",
                    quantity=payload.quantity,
                    reference_type="bin_relocation",
                    reference_id=payload.reference_id,
                    idempotency_key=f"{payload.idempotency_key}:in",
                    actor_user_id=actor,
                ),
            ])
        return InventoryMessageResponse(message="The inventory was relocated successfully.")

    async def create_transfer(
        self, *, payload: StockTransferCreateRequest, actor_user_id: uuid.UUID | None
    ) -> StockTransferResponse:
        actor = self._require_actor(actor_user_id)
        if len({item.lot_id for item in payload.items}) != len(payload.items):
            raise ValidationError("A lot can appear only once in a transfer.")
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            if await repository.transfer_number_exists(payload.transfer_number):
                raise ConflictError("The transfer number already exists.", code="STOCK_TRANSFER_ALREADY_EXISTS")
            source = await repository.get_warehouse(payload.source_warehouse_id)
            destination = await repository.get_warehouse(payload.destination_warehouse_id)
            if source is None or destination is None:
                raise WarehouseNotFoundError()
            transfer = StockTransfers(
                transfer_number=payload.transfer_number,
                source_warehouse_id=payload.source_warehouse_id,
                destination_warehouse_id=payload.destination_warehouse_id,
                status="requested",
                requested_by_user_id=actor,
                created_by=actor,
                updated_by=actor,
            )
            repository.add(transfer)
            await self._uow.flush()
            items: list[StockTransferItems] = []
            for request_item in payload.items:
                lot = await repository.get_lot(request_item.lot_id)
                if lot is None:
                    raise InventoryLotNotFoundError(details={"lotId": str(request_item.lot_id)})
                if lot.warehouse_id != payload.source_warehouse_id:
                    raise ValidationError("Every transfer lot must belong to the source warehouse.")
                item = StockTransferItems(
                    transfer_id=transfer.id,
                    lot_id=request_item.lot_id,
                    requested_qty=request_item.requested_quantity,
                    dispatched_qty=ZERO,
                    received_qty=ZERO,
                    created_by=actor,
                    updated_by=actor,
                )
                items.append(item)
            repository.add_all(items)
            await self._uow.flush()
            return self._transfer_response(transfer, items)

    async def dispatch_transfer(
        self, *, transfer_id: uuid.UUID, actor_user_id: uuid.UUID | None
    ) -> StockTransferResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            transfer = await repository.get_transfer(transfer_id, for_update=True)
            if transfer is None:
                raise NotFoundError("The stock transfer was not found.")
            if transfer.status != "requested":
                raise ConflictError("Only requested transfers can be dispatched.")
            items = await repository.transfer_items(transfer.id, for_update=True)
            for item in items:
                remaining = item.requested_qty
                balances = await repository.balances_for_lot(item.lot_id, for_update=True)
                for balance in balances:
                    if remaining <= 0:
                        break
                    held = await repository.active_hold_quantity(lot_id=item.lot_id, bin_id=balance.bin_id)
                    available = self._available(balance, held)
                    take = min(available, remaining)
                    if take <= 0:
                        continue
                    balance.on_hand_qty -= take
                    balance.updated_by = actor
                    repository.add(
                        StockLedger(
                            warehouse_id=transfer.source_warehouse_id,
                            bin_id=balance.bin_id,
                            lot_id=item.lot_id,
                            movement_type="transfer_out",
                            quantity=-take,
                            reference_type="stock_transfer",
                            reference_id=transfer.id,
                            idempotency_key=f"transfer:{transfer.id}:{item.id}:{balance.id}:dispatch",
                            actor_user_id=actor,
                        )
                    )
                    remaining -= take
                if remaining > 0:
                    raise InsufficientInventoryError(details={"lotId": str(item.lot_id), "shortfall": str(remaining)})
                item.dispatched_qty = item.requested_qty
                item.updated_by = actor
            transfer.status = "dispatched"
            transfer.approved_by_user_id = actor
            transfer.dispatched_at = utc_now()
            transfer.updated_by = actor
            await self._uow.flush()
            return self._transfer_response(transfer, items)

    async def receive_transfer(
        self,
        *,
        transfer_id: uuid.UUID,
        payload: StockTransferReceiveRequest,
        actor_user_id: uuid.UUID | None,
    ) -> StockTransferResponse:
        actor = self._require_actor(actor_user_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            transfer = await repository.get_transfer(transfer_id, for_update=True)
            if transfer is None:
                raise NotFoundError("The stock transfer was not found.")
            if transfer.status not in {"dispatched", "partially_received"}:
                raise ConflictError("Only dispatched transfers can be received.")
            request_key_prefix = f"{payload.idempotency_key}:"
            if await repository.ledger_prefix_exists(request_key_prefix):
                raise ConflictError(
                    "The idempotency key has already been used.",
                    code="IDEMPOTENCY_KEY_REUSED",
                )
            items = await repository.transfer_items(transfer.id, for_update=True)
            by_id = {item.id: item for item in items}
            for index, received in enumerate(payload.items):
                item = by_id.get(received.transfer_item_id)
                if item is None:
                    raise ValidationError("A receive item does not belong to the transfer.")
                remaining = item.dispatched_qty - item.received_qty
                if received.received_quantity > remaining:
                    raise ValidationError("receivedQuantity exceeds the outstanding dispatched quantity.")
                await self._validate_location(repository, transfer.destination_warehouse_id, received.destination_bin_id)
                source_lot = await repository.get_lot(item.lot_id)
                if source_lot is None:
                    raise InventoryLotNotFoundError()
                destination_lot = await repository.find_lot(
                    warehouse_id=transfer.destination_warehouse_id,
                    product_id=source_lot.product_id,
                    variant_id=source_lot.variant_id,
                    batch_number=source_lot.batch_number,
                    expires_at=source_lot.expires_at,
                    for_update=True,
                )
                if destination_lot is None:
                    destination_lot = InventoryLots(
                        warehouse_id=transfer.destination_warehouse_id,
                        product_id=source_lot.product_id,
                        variant_id=source_lot.variant_id,
                        supplier_id=source_lot.supplier_id,
                        batch_number=source_lot.batch_number,
                        manufactured_at=source_lot.manufactured_at,
                        expires_at=source_lot.expires_at,
                        purchase_cost=source_lot.purchase_cost,
                        mrp=source_lot.mrp,
                        quality_status=source_lot.quality_status,
                        recall_status=source_lot.recall_status,
                        received_at=utc_now(),
                        created_by=actor,
                        updated_by=actor,
                    )
                    repository.add(destination_lot)
                    await self._uow.flush()
                balance = await repository.get_balance(
                    warehouse_id=transfer.destination_warehouse_id,
                    bin_id=received.destination_bin_id,
                    lot_id=destination_lot.id,
                    for_update=True,
                )
                if balance is None:
                    balance = StockBalances(
                        warehouse_id=transfer.destination_warehouse_id,
                        bin_id=received.destination_bin_id,
                        lot_id=destination_lot.id,
                        on_hand_qty=ZERO,
                        reserved_qty=ZERO,
                        damaged_qty=ZERO,
                        quarantined_qty=ZERO,
                        created_by=actor,
                        updated_by=actor,
                    )
                    repository.add(balance)
                balance.on_hand_qty += received.received_quantity
                balance.updated_by = actor
                item.received_qty += received.received_quantity
                item.updated_by = actor
                key = f"{payload.idempotency_key}:{index}:{item.id}"
                if await repository.ledger_exists(key):
                    raise ConflictError("The idempotency key has already been used.", code="IDEMPOTENCY_KEY_REUSED")
                repository.add(
                    StockLedger(
                        warehouse_id=transfer.destination_warehouse_id,
                        bin_id=received.destination_bin_id,
                        lot_id=destination_lot.id,
                        movement_type="transfer_in",
                        quantity=received.received_quantity,
                        reference_type="stock_transfer",
                        reference_id=transfer.id,
                        idempotency_key=key,
                        actor_user_id=actor,
                    )
                )
            complete = all(item.received_qty == item.dispatched_qty for item in items)
            transfer.status = "received" if complete else "partially_received"
            transfer.received_at = utc_now() if complete else None
            transfer.updated_by = actor
            await self._uow.flush()
            return self._transfer_response(transfer, items)

    async def get_transfer(self, *, transfer_id: uuid.UUID) -> StockTransferResponse:
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            transfer = await repository.get_transfer(transfer_id)
            if transfer is None:
                raise NotFoundError("The stock transfer was not found.")
            return self._transfer_response(transfer, await repository.transfer_items(transfer.id))

    async def list_inventory(
        self, *, filters: InventoryListFilters, page: PageSpec
    ) -> tuple[InventoryListResponse, int]:
        async with self._uow:
            rows, total = await InventoryRepository(self._uow.session).list_summaries(filters=filters, page=page)
            return InventoryListResponse(items=[self._summary_response(row) for row in rows]), total

    async def list_lots(
        self, *, filters: InventoryListFilters, page: PageSpec
    ) -> tuple[InventoryLotListResponse, int]:
        async with self._uow:
            rows, total = await InventoryRepository(self._uow.session).list_lots(filters=filters, page=page)
            return InventoryLotListResponse(items=[self._lot_response(row) for row in rows]), total

    async def list_locations(
        self, *, filters: InventoryListFilters, page: PageSpec
    ) -> tuple[ProductLocationListResponse, int]:
        async with self._uow:
            rows, total = await InventoryRepository(self._uow.session).list_locations(filters=filters, page=page)
            return ProductLocationListResponse(items=[self._location_response(row) for row in rows]), total

    async def product_inventory(
        self, *, product_id: uuid.UUID, warehouse_id: uuid.UUID | None = None
    ) -> ProductInventoryResponse:
        filters = InventoryListFilters(product_id=product_id, warehouse_id=warehouse_id)
        async with self._uow:
            repository = InventoryRepository(self._uow.session)
            if not await repository.product_exists(product_id):
                raise ProductNotFoundError()
            rows = await repository.product_summaries(
                product_id=product_id,
                warehouse_id=warehouse_id,
            )
        summaries = [self._summary_response(row) for row in rows]
        return ProductInventoryResponse(
            product_id=product_id,
            total_on_hand_quantity=sum((item.on_hand_quantity for item in summaries), ZERO),
            total_reserved_quantity=sum((item.reserved_quantity for item in summaries), ZERO),
            total_damaged_quantity=sum((item.damaged_quantity for item in summaries), ZERO),
            total_quarantined_quantity=sum((item.quarantined_quantity for item in summaries), ZERO),
            total_held_quantity=sum((item.held_quantity for item in summaries), ZERO),
            total_available_quantity=sum((item.available_quantity for item in summaries), ZERO),
            warehouses=summaries,
        )

    async def _validate_location(self, repository: InventoryRepository, warehouse_id: uuid.UUID, bin_id: uuid.UUID) -> None:
        warehouse = await repository.get_warehouse(warehouse_id)
        if warehouse is None:
            raise WarehouseNotFoundError()
        bin_record = await repository.get_bin(bin_id)
        if bin_record is None:
            raise NotFoundError("The warehouse bin was not found.")
        if bin_record.warehouse_id != warehouse_id:
            raise ValidationError("The bin does not belong to the warehouse.", code="INVALID_WAREHOUSE_BIN")
        if warehouse.status != "active" or bin_record.status != "active":
            raise ConflictError("The warehouse and bin must be active.")

    async def _lot_row(
        self, repository: InventoryRepository, lot_id: uuid.UUID, balance_id: uuid.UUID
    ) -> InventoryLotRow:
        row = await repository.get_lot_row(lot_id=lot_id, balance_id=balance_id)
        if row is None:
            raise RuntimeError("Inventory lot could not be reloaded")
        return row

    @staticmethod
    def _assert_sellable_lot(lot: InventoryLots) -> None:
        today = datetime.now(UTC).date()
        if lot.quality_status != "approved":
            raise ConflictError(
                "Only approved inventory can be reserved or committed.",
                code="INVENTORY_NOT_APPROVED",
            )
        if lot.recall_status != "clear":
            raise ConflictError(
                "Recalled inventory is not available for fulfilment.",
                code="INVENTORY_RECALLED",
            )
        if lot.expires_at < today:
            raise ConflictError(
                "Expired inventory is not available for fulfilment.",
                code="INVENTORY_EXPIRED",
            )

    @staticmethod
    def _require_actor(actor_user_id: uuid.UUID | None) -> uuid.UUID:
        if actor_user_id is None:
            raise ValidationError(
                "A valid X-User-ID header is required for inventory mutations.",
                code="AUDIT_IDENTITY_REQUIRED",
            )
        return actor_user_id

    @staticmethod
    def _available(balance: StockBalances, held: Decimal) -> Decimal:
        return balance.on_hand_qty - balance.reserved_qty - balance.damaged_qty - balance.quarantined_qty - held

    def _lot_response(self, row: InventoryLotRow) -> InventoryLotResponse:
        today = datetime.now(UTC).date()
        physical_available = max(self._available(row.balance, row.held), ZERO)
        available = (
            physical_available
            if row.lot.quality_status == "approved"
            and row.lot.recall_status == "clear"
            and row.lot.expires_at >= today
            else ZERO
        )
        return InventoryLotResponse(
            id=row.lot.id,
            warehouse_id=row.lot.warehouse_id,
            warehouse_name=row.warehouse_name,
            product_id=row.lot.product_id,
            product_name=row.product_name,
            sku=row.sku,
            variant_id=row.lot.variant_id,
            bin_id=row.balance.bin_id,
            bin_code=row.bin_code,
            batch_number=row.lot.batch_number,
            manufactured_at=row.lot.manufactured_at,
            expires_at=row.lot.expires_at,
            purchase_cost=row.lot.purchase_cost,
            mrp=row.lot.mrp,
            quality_status=row.lot.quality_status,
            recall_status=row.lot.recall_status,
            on_hand_quantity=row.balance.on_hand_qty,
            reserved_quantity=row.balance.reserved_qty,
            damaged_quantity=row.balance.damaged_qty,
            quarantined_quantity=row.balance.quarantined_qty,
            held_quantity=row.held,
            available_quantity=available,
            is_expired=row.lot.expires_at < today,
            is_expiring_soon=today <= row.lot.expires_at <= today + timedelta(days=self._expiring_soon_days),
            row_version=row.balance.row_version,
        )

    @staticmethod
    def _summary_response(row: InventorySummaryRow) -> InventorySummaryResponse:
        low_stock = row.minimum is not None and row.available <= row.minimum
        return InventorySummaryResponse(
            product_id=row.product_id,
            product_name=row.product_name,
            sku=row.sku,
            warehouse_id=row.warehouse_id,
            warehouse_name=row.warehouse_name,
            on_hand_quantity=row.on_hand,
            reserved_quantity=row.reserved,
            damaged_quantity=row.damaged,
            quarantined_quantity=row.quarantined,
            held_quantity=row.held,
            available_quantity=row.available,
            minimum_quantity=row.minimum,
            maximum_quantity=row.maximum,
            reorder_quantity=row.reorder,
            low_stock=low_stock,
            out_of_stock=row.available <= 0,
            lot_count=row.lot_count,
            next_expiry_date=row.next_expiry,
        )

    @staticmethod
    def _location_response(row: LocationRow) -> ProductLocationResponse:
        return ProductLocationResponse(
            warehouse_id=row.warehouse_id,
            warehouse_name=row.warehouse_name,
            bin_id=row.bin_id,
            bin_code=row.bin_code,
            zone_code=row.zone_code,
            rack_code=row.rack_code,
            lot_id=row.lot_id,
            product_id=row.product_id,
            variant_id=row.variant_id,
            batch_number=row.batch_number,
            on_hand_quantity=row.on_hand,
            available_quantity=row.available,
        )

    @staticmethod
    def _reservation_response(entity: StockReservations) -> InventoryReservationResponse:
        return InventoryReservationResponse(
            id=entity.id,
            reservation_number=entity.reservation_number,
            status=entity.status,
            quantity=entity.quantity,
            expires_at=entity.expires_at,
        )

    @staticmethod
    def _transfer_response(transfer: StockTransfers, items: list[StockTransferItems]) -> StockTransferResponse:
        return StockTransferResponse(
            id=transfer.id,
            transfer_number=transfer.transfer_number,
            source_warehouse_id=transfer.source_warehouse_id,
            destination_warehouse_id=transfer.destination_warehouse_id,
            status=transfer.status,
            dispatched_at=transfer.dispatched_at,
            received_at=transfer.received_at,
            items=[
                StockTransferItemResponse(
                    id=item.id,
                    lot_id=item.lot_id,
                    requested_quantity=item.requested_qty,
                    dispatched_quantity=item.dispatched_qty,
                    received_quantity=item.received_qty,
                )
                for item in items
            ],
        )
