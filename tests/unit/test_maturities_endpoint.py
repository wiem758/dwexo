from fastapi.testclient import TestClient

from mcp_server.config import settings
from mcp_server.main import app


ENDPOINT = "/tools/echeances/rapport"


def test_maturity_endpoint_requires_api_key():
    response = TestClient(app).get(
        ENDPOINT,
        params={"mois": 12, "annee": 2026},
    )

    assert response.status_code == 401


def test_maturity_endpoint_returns_explicit_source_availability():
    response = TestClient(app).get(
        ENDPOINT,
        params={"mois": 12, "annee": 2026},
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code == 200
    report = response.json()
    assert report["echeances_a_payer"]["disponibilite"] == "not_available"
    assert report["echeances_a_encaisser"]["disponibilite"] == "not_available"
    assert report["soldes_bancaires"]["disponibilite"] == "not_available"
    assert report["soldes_caisses"]["disponibilite"] == "not_available"
    assert report["prevision_tresorerie"] is None


def test_maturity_endpoint_rejects_invalid_period():
    response = TestClient(app).get(
        ENDPOINT,
        params={"mois": 13, "annee": 2026},
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code == 422
