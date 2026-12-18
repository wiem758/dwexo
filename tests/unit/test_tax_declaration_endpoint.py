from datetime import date

from fastapi.testclient import TestClient

from mcp_server.config import settings
from mcp_server.main import app
from mcp_server.schemas.tax_declaration_schemas import (
    IndicateurFiscal,
    ReponsePreparationTVA,
    StatutFiscal,
)
from mcp_server.services.database import get_db
from mcp_server.services.tax_declaration_service import (
    tax_declaration_service,
)


ENDPOINT = "/tools/declarations-fiscales/tva"


def _client(monkeypatch):
    async def get_test_db():
        yield object()

    monkeypatch.setitem(app.dependency_overrides, get_db, get_test_db)
    return TestClient(app)


def _report():
    unavailable = IndicateurFiscal(
        statut=StatutFiscal.NON_CALCULABLE,
        explication="Source fiscale manquante.",
    )
    return ReponsePreparationTVA(
        mois=11,
        annee=2026,
        debut_periode=date(2026, 11, 1),
        fin_periode=date(2026, 11, 30),
        nombre_factures_achats=0,
        nombre_factures_non_analysables=0,
        totaux_achats_par_devise=[],
        tva_collectee=unavailable,
        tva_facturee_sur_achats=[],
        tva_deductible=unavailable,
        tva_a_payer=unavailable,
        retenue_a_la_source=unavailable,
        factures=[],
        factures_non_analysables=[],
        nombre_factures_a_verifier=0,
        statut_preparation=StatutFiscal.PARTIEL,
        avertissements=["Rapport préparatoire."],
    )


def test_tax_endpoint_requires_api_key():
    response = TestClient(app).get(ENDPOINT, params={"mois": 11, "annee": 2026})

    assert response.status_code == 401


def test_tax_endpoint_validates_reporting_period(monkeypatch):
    client = _client(monkeypatch)

    response = client.get(
        ENDPOINT,
        params={"mois": 13, "annee": 2026},
        headers={"X-API-Key": settings.MCP_API_KEY},
    )

    assert response.status_code == 422


def test_tax_endpoint_returns_report_and_csv_export(monkeypatch):
    async def preparer(db, mois, annee):
        assert (mois, annee) == (11, 2026)
        return _report()

    monkeypatch.setattr(tax_declaration_service, "preparer", preparer)
    client = _client(monkeypatch)
    headers = {"X-API-Key": settings.MCP_API_KEY}

    response = client.get(
        ENDPOINT,
        params={"mois": 11, "annee": 2026},
        headers=headers,
    )
    csv_response = client.get(
        f"{ENDPOINT}/export.csv",
        params={"mois": 11, "annee": 2026},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["statut_preparation"] == "partiel"
    assert response.json()["tva_a_payer"]["montant"] is None
    assert csv_response.status_code == 200
    assert "text/csv" in csv_response.headers["content-type"]
    assert "attachment;" in csv_response.headers["content-disposition"]
    assert "TVA a payer" in csv_response.text
