from fastapi.testclient import TestClient

from mcp_server.config import settings
from mcp_server.main import app
from mcp_server.services.database import get_db
from mcp_server.services.expense_analysis_service import (
    expense_analysis_service,
)


ENDPOINT = "/tools/depenses/evolution"


def _client_with_database_override(monkeypatch):
    async def get_test_db():
        yield object()

    monkeypatch.setitem(app.dependency_overrides, get_db, get_test_db)
    return TestClient(app)


def test_evolution_endpoint_requires_api_key():
    client = TestClient(app)
    response = client.get(ENDPOINT)
    invalid_key_response = client.get(
        ENDPOINT,
        headers={"X-API-Key": "invalid-key"},
    )

    assert response.status_code == 401
    assert invalid_key_response.status_code == 401


def test_evolution_endpoint_validates_period(monkeypatch):
    client = _client_with_database_override(monkeypatch)

    response = client.get(
        ENDPOINT,
        params={"jours": 1},
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code == 422


def test_evolution_endpoint_returns_typed_analysis(monkeypatch):
    async def analyser(db, jours):
        assert jours == 14
        return {
            "periode_actuelle": {"debut": "2026-03-17", "fin": "2026-03-30"},
            "periode_precedente": {
                "debut": "2026-03-03",
                "fin": "2026-03-16",
            },
            "evolutions_par_devise": [],
            "avertissements": ["Analyse fondée sur les factures OCR."],
        }

    monkeypatch.setattr(expense_analysis_service, "analyser", analyser)
    client = _client_with_database_override(monkeypatch)

    response = client.get(
        ENDPOINT,
        params={"jours": 14},
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code == 200
    assert response.json()["periode_actuelle"] == {
        "debut": "2026-03-17",
        "fin": "2026-03-30",
    }
    assert response.json()["evolutions_par_devise"] == []
