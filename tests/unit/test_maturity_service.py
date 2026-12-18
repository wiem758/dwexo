import asyncio
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from mcp_server.schemas.maturity_schemas import (
    EcheanceFinanciere,
    SoldeTresorerie,
    TypeInstrument,
)
from mcp_server.services.maturity_service import MaturityService


def test_financial_contracts_normalize_currency_and_allow_overdraft_balances():
    echeance = EcheanceFinanciere(
        reference="CH-10",
        instrument=TypeInstrument.CHEQUE,
        tiers="Fournisseur",
        date_echeance=date(2026, 12, 20),
        montant=Decimal("1250"),
        devise="tnd",
    )
    solde = SoldeTresorerie(
        compte_id="BANK-1",
        libelle="Compte principal",
        montant=Decimal("-250"),
        devise="tnd",
        date_solde=date(2026, 12, 1),
    )

    assert echeance.devise == "TND"
    assert solde.devise == "TND"
    assert solde.montant == Decimal("-250")

    with pytest.raises(ValidationError):
        EcheanceFinanciere(
            reference="CH-11",
            instrument=TypeInstrument.CHEQUE,
            tiers="Fournisseur",
            date_echeance=date(2026, 12, 20),
            montant=Decimal("0"),
            devise="TND",
        )


def test_maturity_report_exposes_unavailable_sources_without_forecast():
    report = asyncio.run(
        MaturityService().preparer_rapport(mois=12, annee=2026)
    )

    assert report.debut_periode.isoformat() == "2026-12-01"
    assert report.fin_periode.isoformat() == "2026-12-31"
    assert report.echeances_a_payer.disponibilite.value == "not_available"
    assert report.echeances_a_encaisser.disponibilite.value == "not_available"
    assert report.soldes_bancaires.disponibilite.value == "not_available"
    assert report.soldes_caisses.disponibilite.value == "not_available"
    assert report.soldes_bancaires.endpoint == "/bank-account/all"
    assert report.soldes_bancaires.parametres_endpoint == {
        "trend": False,
        "months": 0,
    }
    assert report.statut_prevision_tresorerie.value == "not_available"
    assert report.prevision_tresorerie is None
    assert report.echeances_a_payer.echeances == []
    assert report.soldes_bancaires.soldes == []


@pytest.mark.parametrize(
    ("mois", "annee"),
    [(0, 2026), (13, 2026), (12, 1999), (12, 2101)],
)
def test_maturity_report_rejects_invalid_period(mois, annee):
    with pytest.raises(ValueError):
        asyncio.run(
            MaturityService().preparer_rapport(mois=mois, annee=annee)
        )
