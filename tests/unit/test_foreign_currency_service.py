from decimal import Decimal
from types import SimpleNamespace

import pytest

from mcp_server.services.foreign_currency_service import ForeignCurrencyService


class FakeRepository:
    def __init__(self, rows):
        self.rows = rows

    async def obtenir(self, db, facture_id):
        return self.rows.get(facture_id)


def invoice_row(
    *,
    devise="EUR",
    date_echeance="2027-01-14",
    montant_ttc=12000,
    remise_anticipee=120,
):
    return SimpleNamespace(
        donnees_ocr={
            "numero_facture": "RE-2026-7741",
            "fournisseur": "Euro Pieces GmbH",
            "date_facture": "2026-11-30",
            "date_echeance": date_echeance,
            "montant_ht": 12000,
            "montant_tva": 0,
            "montant_ttc": montant_ttc,
            "devise": devise,
            "remise_anticipee": remise_anticipee,
            "taux_penalite_retard": None,
            "confiance_ocr": 0.99,
            "champs_a_verifier": [],
        }
    )


def test_foreign_currency_calculates_millime_accurate_scenarios():
    repository = FakeRepository({41: invoice_row()})
    service = ForeignCurrencyService(repository=repository)

    report = __import__("asyncio").run(
        service.analyser(
            object(),
            facture_id=41,
            taux_actuel_tnd_pour_devise=Decimal("3.400"),
            source_taux_saisie="Saisie de test",
        )
    )

    assert report.facture.devise == "EUR"
    assert report.facture.montant_devise == Decimal("12000.000")
    assert report.cout_actuel_tnd == Decimal("40392.000")
    assert report.montant_escompte_tnd == Decimal("408.000")
    assert report.taux_bct_du_jour.statut.value == "not_available"
    assert report.tresorerie.statut.value == "not_available"
    assert report.iban_fournisseur.statut.value == "not_available"
    assert len(report.scenarii) == 5

    base = next(
        item for item in report.scenarii
        if item.variation_pct == Decimal("0")
    )
    hausse = next(
        item for item in report.scenarii
        if item.variation_pct == Decimal("5")
    )
    assert base.montant_tnd == Decimal("40392.000")
    assert hausse.montant_tnd == Decimal("42411.600")


def test_foreign_currency_rejects_tnd_invoice_and_missing_due_date():
    service = ForeignCurrencyService(
        repository=FakeRepository(
            {
                42: invoice_row(devise="TND"),
                43: invoice_row(date_echeance=None),
            }
        )
    )

    tnd_report = __import__("asyncio").run(
        service.analyser(object(), facture_id=42)
    )
    due_report = __import__("asyncio").run(
        service.analyser(object(), facture_id=43)
    )

    assert tnd_report.facture.statut.value == "refusee"
    assert any("TND" in item for item in tnd_report.facture.anomalies)
    assert due_report.facture.statut.value == "refusee"
    assert due_report.scenarii == []


def test_foreign_currency_rejects_unknown_or_missing_invoice():
    service = ForeignCurrencyService(repository=FakeRepository({}))

    with pytest.raises(ValueError, match="positif"):
        __import__("asyncio").run(
            service.analyser(object(), facture_id=0)
        )

    with pytest.raises(LookupError, match="introuvable"):
        __import__("asyncio").run(
            service.analyser(object(), facture_id=999)
        )
