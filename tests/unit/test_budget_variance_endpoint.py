from fastapi.testclient import TestClient

from mcp_server.config import settings
from mcp_server.main import app


ENDPOINT = "/tools/budgets/comparer"


def test_budget_variance_endpoint_requires_api_key():
    response = TestClient(app).post(
        ENDPOINT,
        json={"mois": 11, "annee": 2026, "budgets": [], "depenses": []},
    )

    assert response.status_code == 401


def test_budget_variance_endpoint_returns_calculation():
    response = TestClient(app).post(
        ENDPOINT,
        headers={"X-API-Key": settings.MCP_API_KEY},
        json={
            "mois": 11,
            "annee": 2026,
            "budgets": [
                {"departement": "Informatique", "budget_prevu": 10000}
            ],
            "depenses": [
                {"departement": "Informatique", "depense_reelle": 12000}
            ],
        },
    )

    assert response.status_code == 200
    report = response.json()
    assert report["nombre_departements_en_depassement"] == 1
    assert report["ecarts_departements"][0]["ecart"] == "2000.000"
    assert report["ecarts_departements"][0]["ecart_pct"] == "20.00"
