# Inventory Rules

## Quantity model

The source schema stores these balance buckets:

- on-hand
- reserved
- damaged
- quarantined
- allocated where present in the source mapping

Active holds are separate rows. The service calculates sellable availability as:

```text
available = on_hand - reserved - damaged - quarantined - active_holds
```

No incoming-quantity field is fabricated. Incoming state should be derived from procurement or transfer workflows when those services expose it.

## Lot rules

- Product and warehouse must exist.
- Optional variant must belong to the product.
- Bin must belong to the warehouse and both must be active.
- Manufacture date must be earlier than expiry date.
- Initial and monetary quantities must be non-negative.
- Lot uniqueness follows warehouse/product/variant/batch/expiry constraints.
- Quality and recall states are respected by availability/search aggregation.

## Adjustment rules

- Adjustment requests require `X-User-ID`.
- The target lot and balance are locked.
- Idempotency key reuse is rejected.
- Negative adjustments cannot reduce on-hand below zero.
- The adjustment header/item and ledger row are written in the same transaction.
- The ledger quantity uses a signed delta.

## Reservation state

```text
active -> released
active -> committed
active -> expired
```

Creating a reservation locks the balance and verifies available quantity after active holds are included. It increments `reserved_qty` without changing on-hand.

Release decrements reserved quantity. Commit decrements both reserved and on-hand quantities and writes one idempotent ledger movement. A scheduled platform job calls `POST /api/v1/product-inventory/reservations/expire`; the worker claims elapsed active reservations with `FOR UPDATE SKIP LOCKED` and decrements the corresponding reserved quantities in the same transaction.

## Holds

A hold reduces availability but does not modify on-hand or reserved quantity. The service rejects a hold larger than currently available stock. Release changes hold state; it does not mutate the balance because availability is calculated from active holds.

## Relocation

Relocation moves a quantity for one lot between bins in the same warehouse. It:

1. Validates both bins.
2. Locks source/destination balances in deterministic order.
3. Rejects movement of unavailable or reserved/damaged/quarantined stock.
4. Decrements source on-hand and increments/creates destination balance.
5. Writes an idempotent ledger record.

`/product-locations` is a projection over the physical stock schema, not a separate location table.

## Stock transfer

Transfer creation records a source warehouse, destination warehouse, and item quantities. Dispatch locks source balances and removes stock while writing movement records. Receive locks/creates destination balances, adds stock, and completes the transfer state. Invalid repeated or out-of-order state transitions are rejected.

The implementation maps transfer behavior to the existing transfer tables; it does not invent shipment or procurement entities.

## Concurrency strategy

The service uses pessimistic row locking for quantity mutations:

- `SELECT ... FOR UPDATE` for balances, lots, reservations, holds, and transfer headers.
- Deterministic UUID ordering when multiple balance rows are locked.
- Availability checks performed after locks are acquired.
- One Unit of Work transaction for all related records.
- Unique idempotency keys for ledger-producing operations. Multi-item transfer receipt keys are checked as one request prefix while the transfer header is locked.

This strategy was selected because the schema already models mutable stock balances and does not provide a domain-specific compare-and-swap version on every inventory command. It prioritizes correctness under concurrent pharmacy ordering and warehouse operations.

## Low stock and expiry

Inventory summary joins replenishment rules to expose minimum, maximum, and reorder quantities. Filters support in-stock/out-of-stock, low-stock, expired, and expiring-soon behavior where represented by query schemas.

Expired lots and non-approved/recall-blocked lots should not be treated as generally sellable. The current search/availability projections apply the source quality and recall fields; operational release processes remain outside generic catalogue CRUD.

## Warehouse deactivation

A warehouse may not be deactivated while any balance has positive on-hand, reserved, damaged, or quarantined stock. Stock must be transferred, adjusted, or otherwise resolved first.

## Audit and ledger policy

Stock ledger rows are treated as immutable history. Corrections are represented by compensating adjustments rather than editing prior movement records. Future domain-event publication should use an outbox written in the same transaction, not a synchronous broker call.
