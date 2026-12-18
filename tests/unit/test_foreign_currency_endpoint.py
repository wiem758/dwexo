from fastapi.testclient import TestClient

from mcp_server.config import settings
from mcp_server.main import app


ENDPOINT = "/tools/factures-devises/41/analyser"


def test_foreign_currency_endpoint_requires_api_key():
    response = TestClient(app).get(ENDPOINT)

    assert response.status_code == 401


def test_foreign_currency_endpoint_rejects_invalid_invoice_id():
    response = TestClient(app).get(
        "/tools/factures-devises/0/analyser",
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code in (404, 422)
