from fastapi.testclient import TestClient

from mcp_server.config import settings
from mcp_server.main import app


ENDPOINT = "/tools/factures/controle-prepaiement"


def test_prepayment_endpoint_requires_api_key():
    response = TestClient(app).post(
        ENDPOINT,
        json={"facture_id": 15},
    )

    assert response.status_code == 401


def test_prepayment_endpoint_rejects_missing_invoice_id():
    response = TestClient(app).post(
        ENDPOINT,
        headers={"X-API-Key": settings.MCP_API_KEY},
        json={"facture_id": 0},
    )

    assert response.status_code == 422
