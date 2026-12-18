from fastapi.testclient import TestClient

from mcp_server.config import settings
from mcp_server.main import app
from mcp_server.services.database import get_db
from mcp_server.services.fraud_detection_service import (
    fraud_detection_service,
)


ENDPOINT = "/tools/risque-factures/42/analyser"


def _client_with_database_override(monkeypatch):
    async def get_test_db():
        yield object()

    monkeypatch.setitem(app.dependency_overrides, get_db, get_test_db)
    return TestClient(app)


def test_fraud_endpoint_requires_api_key():
    client = TestClient(app)

    assert client.get(ENDPOINT).status_code == 401
    assert client.get(
        ENDPOINT,
        headers={"X-API-Key": "wrong-key"},
    ).status_code == 401


def test_fraud_endpoint_maps_missing_invoice_to_404(monkeypatch):
    async def analyser_facture(db, facture_id):
        raise LookupError(f"Facture {facture_id} introuvable.")

    monkeypatch.setattr(
        fraud_detection_service,
        "analyser_facture",
        analyser_facture,
    )
    client = _client_with_database_override(monkeypatch)

    response = client.get(
        ENDPOINT,
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code == 404
    assert "42 introuvable" in response.json()["detail"]


def test_fraud_endpoint_returns_typed_report(monkeypatch):
    async def analyser_facture(db, facture_id):
        assert facture_id == 42
        return {
            "facture_id": 42,
            "numero_facture": "TP-2026-245",
            "fournisseur": "Tunisie Pièces",
            "montant_ttc": 12500,
            "devise": "TND",
            "score_risque": 20,
            "maximum_points_evalues": 20,
            "niveau_risque": "indetermine",
            "evaluation_complete": False,
            "controles": [],
            "doublons_potentiels": [],
            "statut_paiement": "inconnu",
            "blocage_recommande": False,
            "blocage_effectif": False,
            "paiement_autorise_par_analyse": False,
            "recommandations": ["Vérification humaine nécessaire."],
            "avertissements": ["Contrôles incomplets."],
        }

    monkeypatch.setattr(
        fraud_detection_service,
        "analyser_facture",
        analyser_facture,
    )
    client = _client_with_database_override(monkeypatch)

    response = client.get(
        ENDPOINT,
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code == 200
    assert response.json()["evaluation_complete"] is False
    assert response.json()["blocage_effectif"] is False


def test_fraud_endpoint_rejects_non_positive_invoice_id():
    client = TestClient(app)

    response = client.get(
        "/tools/risque-factures/0/analyser",
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code == 422
