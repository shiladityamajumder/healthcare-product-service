import uuid
from datetime import UTC, datetime

from app.events.contracts import DomainEvent, EventName, ProductLifecyclePayload


def test_event_contract_uses_reserved_name_and_camel_case() -> None:
    product_id = uuid.uuid4()
    payload = ProductLifecyclePayload(
        product_id=product_id,
        sku="SKU-1",
        status="active",
        row_version=1,
    )
    event = DomainEvent(
        event_id=uuid.uuid4(),
        event_name=EventName.PRODUCT_CREATED,
        occurred_at=datetime.now(UTC),
        aggregate_id=product_id,
        payload=payload.model_dump(mode="json", by_alias=True),
    )
    dumped = event.model_dump(mode="json", by_alias=True)
    assert dumped["eventName"] == "product.created"
    assert dumped["payload"]["productId"] == str(product_id)
    assert "rowVersion" in dumped["payload"]
