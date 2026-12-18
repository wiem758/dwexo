import asyncio
from datetime import date

from mcp_server.services.tax_declaration_service import TaxDeclarationService


class FakeInvoiceRepository:
    def __init__(self, rows):
        self.rows = rows
        self.period = None

    async def lister_sur_periode(self, db, date_debut, date_fin):
        self.period = (date_debut, date_fin)
        return self.rows


def _row(
    facture_id,
    number,
    supplier,
    date_facture,
    montant_ht,
    montant_tva,
    montant_ttc,
    devise="TND",
    **extra,
):
    data = {
        "numero_facture": number,
        "fournisseur": supplier,
        "date_facture": date_facture,
        "montant_ht": montant_ht,
        "montant_tva": montant_tva,
        "montant_ttc": montant_ttc,
        "devise": devise,
        **extra,
    }
    return {
        "facture_id": facture_id,
        "numero_facture": number,
        "fournisseur": supplier,
        "montant_ttc": montant_ttc,
        "devise": devise,
        "donnees_ocr": data,
        "date_creation": f"{date_facture or '2026-11-15'}T10:00:00+00:00",
    }


def test_tax_preparation_sums_explicit_purchase_vat_by_currency_only():
    repository = FakeInvoiceRepository(
        [
            _row(1, "FA-101", "Tunisie Pièces", "2026-11-05", 1000, 190, 1190),
            _row(2, "FA-102", "Global Services", "2026-11-12", 2000, 380, 2380),
            _row(3, "FA-EUR", "EU Supplier", "2026-11-14", 100, 19, 119, "EUR"),
        ]
    )
    service = TaxDeclarationService(repository=repository)

    report = asyncio.run(service.preparer(object(), mois=11, annee=2026))
    tnd = next(
        item for item in report.totaux_achats_par_devise if item.devise == "TND"
    )
    tva_tnd = next(
        item for item in report.tva_facturee_sur_achats if item.devise == "TND"
    )

    assert repository.period == (date(2026, 11, 1), date(2026, 11, 30))
    assert tnd.total_ht == 3000
    assert tnd.total_tva_facturee == 570
    assert tnd.total_ttc == 3570
    assert tva_tnd.montant == 570
    assert tva_tnd.statut.value == "a_verifier"
    assert report.tva_collectee.montant is None
    assert report.tva_deductible.montant is None
    assert report.tva_a_payer.montant is None
    assert report.retenue_a_la_source.montant is None
    assert report.statut_preparation.value == "partiel"
    assert any("factures de vente" in item for item in report.avertissements)


def test_tax_preparation_flags_missing_data_and_arithmetic_mismatch():
    repository = FakeInvoiceRepository(
        [
            _row(
                1,
                "FA-103",
                "Supplier A",
                None,
                1000,
                100,
                1200,
                champs_a_verifier=["montant_tva"],
            ),
            _row(2, "FA-104", "Supplier B", "2026-11-20", 500, None, 595),
        ]
    )
    service = TaxDeclarationService(repository=repository)

    report = asyncio.run(service.preparer(object(), mois=11, annee=2026))

    assert report.nombre_factures_achats == 2
    assert report.nombre_factures_a_verifier == 2
    assert report.factures[0].date_facture_absente is True
    assert report.factures[0].date_utilisee_pour_periode == date(2026, 11, 15)
    assert any("HT + TVA" in issue for issue in report.factures[0].anomalies)
    assert any("Montant TVA absent" in issue for issue in report.factures[1].anomalies)
    assert report.totaux_achats_par_devise[0].tva_facturee_complete is False
    assert report.tva_facturee_sur_achats[0].statut.value == "partiel"


def test_tax_preparation_handles_missing_ttc_and_malformed_ocr_data():
    missing_ttc = _row(
        1,
        "FA-105",
        "Supplier A",
        "2026-11-20",
        500,
        95,
        None,
    )
    malformed = _row(
        2,
        "FA-106",
        "Supplier B",
        "2026-11-21",
        100,
        19,
        119,
    )
    malformed["donnees_ocr"] = ["invalid", "OCR", "payload"]
    service = TaxDeclarationService(
        repository=FakeInvoiceRepository([missing_ttc, malformed])
    )

    report = asyncio.run(service.preparer(object(), mois=11, annee=2026))

    assert report.nombre_factures_achats == 0
    assert report.nombre_factures_non_analysables == 2
    assert [item.facture_id for item in report.factures_non_analysables] == [1, 2]
    assert report.factures_non_analysables[0].erreurs


def test_csv_export_contains_summary_rows_and_anomaly_details():
    service = TaxDeclarationService(repository=FakeInvoiceRepository([]))
    report = asyncio.run(service.preparer(object(), mois=11, annee=2026))

    exported = service.exporter_csv(report)

    assert "Section,Facture,Tiers,Date,Devise" in exported
    assert "TVA collectee" in exported
    assert "Retenue a la source" in exported


def test_invalid_month_or_year_is_rejected():
    service = TaxDeclarationService(repository=FakeInvoiceRepository([]))

    for month, year in ((13, 2026), (11, 1999)):
        try:
            asyncio.run(service.preparer(object(), mois=month, annee=year))
        except ValueError:
            continue
        raise AssertionError("Invalid reporting periods must be rejected.")
