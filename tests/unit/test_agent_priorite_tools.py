import asyncio
import json
from types import SimpleNamespace

import pytest

from agent.tools import priorite_tools


class FakeDatabaseSession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False


def test_recuperer_factures_uses_persisted_invoice_repository(monkeypatch):
    async def lister_recentes(db, limite):
        assert limite == 5
        return [{"facture_id": 12, "numero_facture": "FAC-12"}]

    monkeypatch.setattr(
        priorite_tools,
        "AsyncSessionLocal",
        FakeDatabaseSession,
    )
    monkeypatch.setattr(
        priorite_tools.facture_repository,
        "lister_recentes",
        lister_recentes,
    )

    resultat = asyncio.run(
        priorite_tools.recuperer_factures.ainvoke({"limite": 5})
    )

    assert '"facture_id": 12' in resultat
    assert "FAC-12" in resultat


def test_recuperer_factures_rejects_unbounded_limit():
    with pytest.raises(ValueError, match="entre 1 et 50"):
        asyncio.run(
            priorite_tools.recuperer_factures.ainvoke({"limite": 1000})
        )


def test_analyser_evolution_depenses_calls_authenticated_endpoint(monkeypatch):
    received = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"evolutions_par_devise": []}

    class FakeHttpClient:
        def __init__(self, **kwargs):
            received["client"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def get(self, endpoint, params):
            received["endpoint"] = endpoint
            received["params"] = params
            return FakeResponse()

    monkeypatch.setattr(
        priorite_tools,
        "httpx",
        type("HttpxStub", (), {"AsyncClient": FakeHttpClient}),
    )

    resultat = json.loads(
        asyncio.run(
            priorite_tools.analyser_evolution_depenses.ainvoke({"jours": 30})
        )
    )

    assert received["endpoint"] == "/tools/depenses/evolution"
    assert received["params"] == {"jours": 30}
    assert received["client"]["headers"]["X-API-Key"]
    assert received["client"]["timeout"] > 0
    assert resultat["evolutions_par_devise"] == []


def test_analyser_evolution_depenses_rejects_unbounded_period():
    with pytest.raises(ValueError, match="entre 7 et 365"):
        asyncio.run(
            priorite_tools.analyser_evolution_depenses.ainvoke({"jours": 1000})
        )


def test_analyser_risque_facture_calls_authenticated_analysis_endpoint(monkeypatch):
    received = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"facture_id": 42, "niveau_risque": "indetermine"}

    class FakeHttpClient:
        def __init__(self, **kwargs):
            received["client"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def get(self, endpoint):
            received["endpoint"] = endpoint
            return FakeResponse()

    monkeypatch.setattr(
        priorite_tools,
        "httpx",
        type("HttpxStub", (), {"AsyncClient": FakeHttpClient}),
    )

    resultat = json.loads(
        asyncio.run(
            priorite_tools.analyser_risque_facture.ainvoke({"facture_id": 42})
        )
    )

    assert received["endpoint"] == "/tools/risque-factures/42/analyser"
    assert received["client"]["headers"]["X-API-Key"]
    assert resultat["niveau_risque"] == "indetermine"


def test_analyser_risque_facture_rejects_non_positive_id():
    with pytest.raises(ValueError, match="doit être positif"):
        asyncio.run(
            priorite_tools.analyser_risque_facture.ainvoke({"facture_id": 0})
        )


def test_preparer_declaration_tva_calls_authenticated_period_endpoint(monkeypatch):
    received = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "mois": 11,
                "annee": 2026,
                "statut_preparation": "partiel",
            }

    class FakeHttpClient:
        def __init__(self, **kwargs):
            received["client"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def get(self, endpoint, params):
            received["endpoint"] = endpoint
            received["params"] = params
            return FakeResponse()

    monkeypatch.setattr(
        priorite_tools,
        "httpx",
        type("HttpxStub", (), {"AsyncClient": FakeHttpClient}),
    )

    resultat = json.loads(
        asyncio.run(
            priorite_tools.preparer_declaration_tva.ainvoke(
                {"mois": 11, "annee": 2026}
            )
        )
    )

    assert received["endpoint"] == "/tools/declarations-fiscales/tva"
    assert received["params"] == {"mois": 11, "annee": 2026}
    assert received["client"]["headers"]["X-API-Key"]
    assert resultat["statut_preparation"] == "partiel"


def test_preparer_declaration_tva_rejects_invalid_period():
    with pytest.raises(ValueError, match="mois"):
        asyncio.run(
            priorite_tools.preparer_declaration_tva.ainvoke(
                {"mois": 0, "annee": 2026}
            )
        )


def test_consulter_echeances_financieres_calls_authenticated_report_endpoint(
    monkeypatch,
):
    received = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "echeances_a_payer": {"disponibilite": "not_available"},
                "prevision_tresorerie": None,
            }

    class FakeHttpClient:
        def __init__(self, **kwargs):
            received["client"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def get(self, endpoint, params):
            received["endpoint"] = endpoint
            received["params"] = params
            return FakeResponse()

    monkeypatch.setattr(
        priorite_tools,
        "httpx",
        type("HttpxStub", (), {"AsyncClient": FakeHttpClient}),
    )

    resultat = json.loads(
        asyncio.run(
            priorite_tools.consulter_echeances_financieres.ainvoke(
                {"mois": 12, "annee": 2026}
            )
        )
    )

    assert received["endpoint"] == "/tools/echeances/rapport"
    assert received["params"] == {"mois": 12, "annee": 2026}
    assert received["client"]["headers"]["X-API-Key"]
    assert resultat["prevision_tresorerie"] is None


def test_consulter_echeances_financieres_rejects_invalid_period():
    with pytest.raises(ValueError, match="mois"):
        asyncio.run(
            priorite_tools.consulter_echeances_financieres.ainvoke(
                {"mois": 13, "annee": 2026}
            )
        )


def test_analyser_facture_devise_calls_authenticated_endpoint(monkeypatch):
    received = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "facture": {"devise": "EUR"},
                "taux_bct_du_jour": {"statut": "not_available"},
                "scenarii": [],
            }

    class FakeHttpClient:
        def __init__(self, **kwargs):
            received["client"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def get(self, endpoint, params):
            received["endpoint"] = endpoint
            received["params"] = params
            return FakeResponse()

    monkeypatch.setattr(
        priorite_tools,
        "httpx",
        type("HttpxStub", (), {"AsyncClient": FakeHttpClient}),
    )

    resultat = json.loads(
        asyncio.run(
            priorite_tools.analyser_facture_devise.ainvoke(
                {
                    "facture_id": 41,
                    "taux_actuel_tnd_pour_devise": 3.4,
                    "source_taux_saisie": "Saisie de test",
                }
            )
        )
    )

    assert received["endpoint"] == "/tools/factures-devises/41/analyser"
    assert received["params"]["taux_actuel_tnd_pour_devise"] == 3.4
    assert received["client"]["headers"]["X-API-Key"]
    assert resultat["facture"]["devise"] == "EUR"


def test_analyser_facture_devise_rejects_invalid_input():
    with pytest.raises(ValueError, match="positif"):
        asyncio.run(
            priorite_tools.analyser_facture_devise.ainvoke({"facture_id": 0})
        )

    with pytest.raises(ValueError, match="positif"):
        asyncio.run(
            priorite_tools.analyser_facture_devise.ainvoke(
                {"facture_id": 41, "taux_actuel_tnd_pour_devise": 0}
            )
        )


def test_analyser_ecarts_budget_calls_authenticated_endpoint(monkeypatch):
    received = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "nombre_departements_en_depassement": 1,
                "ecarts_departements": [],
            }

    class FakeHttpClient:
        def __init__(self, **kwargs):
            received["client"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def post(self, endpoint, json):
            received["endpoint"] = endpoint
            received["json"] = json
            return FakeResponse()

    monkeypatch.setattr(
        priorite_tools,
        "httpx",
        type("HttpxStub", (), {"AsyncClient": FakeHttpClient}),
    )

    demande = json.dumps(
        {
            "mois": 11,
            "annee": 2026,
            "budgets": [
                {"departement": "Informatique", "budget_prevu": 10000}
            ],
            "depenses": [
                {"departement": "Informatique", "depense_reelle": 12000}
            ],
        }
    )
    resultat = json.loads(
        asyncio.run(
            priorite_tools.analyser_ecarts_budget.ainvoke(
                {"demande_json": demande}
            )
        )
    )

    assert received["endpoint"] == "/tools/budgets/comparer"
    assert received["json"]["mois"] == 11
    assert received["client"]["headers"]["X-API-Key"]
    assert resultat["nombre_departements_en_depassement"] == 1


def test_controler_facture_avant_paiement_calls_read_only_endpoint(monkeypatch):
    received = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "facture_id": 15,
                "paiement_execute": False,
                "blocage_effectif": False,
            }

    class FakeHttpClient:
        def __init__(self, **kwargs):
            received["client"] = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def post(self, endpoint, json):
            received["endpoint"] = endpoint
            received["json"] = json
            return FakeResponse()

    monkeypatch.setattr(
        priorite_tools,
        "httpx",
        type("HttpxStub", (), {"AsyncClient": FakeHttpClient}),
    )

    demande = json.dumps(
        {
            "facture_id": 15,
            "taux_tva_pct": 19,
            "timbre_fiscal": 1,
        }
    )
    resultat = json.loads(
        asyncio.run(
            priorite_tools.controler_facture_avant_paiement.ainvoke(
                {"demande_json": demande}
            )
        )
    )

    assert received["endpoint"] == "/tools/factures/controle-prepaiement"
    assert received["json"]["facture_id"] == 15
    assert received["client"]["headers"]["X-API-Key"]
    assert resultat["paiement_execute"] is False


def test_classer_factures_validates_context_and_uses_deterministic_explanation(
    monkeypatch,
):
    received = {}

    async def analyser_factures(demande, db):
        received["demande"] = demande
        return SimpleNamespace(model_dump_json=lambda: '{"nombre_factures":1}')

    monkeypatch.setattr(
        priorite_tools,
        "AsyncSessionLocal",
        FakeDatabaseSession,
    )
    monkeypatch.setattr(
        priorite_tools.priorite_factures_service,
        "analyser_factures",
        analyser_factures,
    )

    demande = {
        "factures": [
            {
                "facture_id": 12,
                "fournisseur": {"categorie": "bureau"},
                "tresorerie": {
                    "solde_disponible": 1000,
                    "encaissements_prevus": 0,
                    "decaissements_prevus": 0,
                },
            }
        ],
        "avec_explication_ia": True,
    }
    resultat = asyncio.run(
        priorite_tools.classer_factures.ainvoke(
            {"demande_json": json.dumps(demande)}
        )
    )

    assert resultat == '{"nombre_factures":1}'
    assert received["demande"].avec_explication_ia is False
    assert received["demande"].factures[0].facture_id == 12
