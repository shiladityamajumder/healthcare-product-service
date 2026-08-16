from app.common.pagination import PageSpec
from app.common.response import APIResponse
from app.core.request_context import RequestIdentity, reset_request_context, set_request_context


def test_page_metadata_for_middle_page() -> None:
    meta = PageSpec(page=2, page_size=10).metadata(25)
    assert meta.total_pages == 3
    assert meta.has_next_page is True
    assert meta.has_previous_page is True
    assert meta.model_dump(by_alias=True)["pageSize"] == 10


def test_response_uses_auth_service_envelope_and_camel_case_meta() -> None:
    tokens = set_request_context(
        request_id="request-1",
        correlation_id="correlation-1",
        api_version="v1",
        identity=RequestIdentity(user_id=None, role=None),
    )
    try:
        response = APIResponse.success(data={"productId": "1"})
        body = response.body.decode()
        assert '"success":true' in body
        assert '"error":null' in body
        assert '"requestId":"request-1"' in body
        assert response.headers["X-Correlation-ID"] == "correlation-1"
    finally:
        reset_request_context(tokens)
