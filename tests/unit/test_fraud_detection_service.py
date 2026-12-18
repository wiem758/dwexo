import asyncio
from datetime import date
from types import SimpleNamespace

from mcp_server.schemas.fraud_detection_schemas import (
    NiveauRisque,
    StatutControle,
)
from mcp_server.services.fraud_detection_service import FraudDetectionService


def _stored(invoice_id, number, amount, invoice_date="2026-12-01"):
    return SimpleNamespace(
        id=invoice_id,
        fournisseur="Tunisie Pièces",
        devise="TND",
        date_creation=date.fromisoformat(invoice_date),
        donnees_ocr={
            "numero_facture": number,
            "fournisseur": "Tunisie Pièces",
            "date_facture": invoice_date,
            "montant_ttc": amount,
            "devise": "TND",
        },
    )


class FakeInvoiceRepository:
    def __init__(self, current, history):
        self.current = current
        self.history = history

    async def obtenir(self, db, facture_id):
        return self.current if self.current.id == facture_id else None

    async def compter_historique_fournisseur(self, db, fournisseur):
        return len(self.history) + 1

    async def historique_fournisseur(self, db, fournisseur, limite):
        return [
            {
                "facture_id": invoice.id,
                "numero_facture": invoice.donnees_ocr["numero_facture"],
                "fournisseur": invoice.fournisseur,
                "montant_ttc": invoice.donnees_ocr["montant_ttc"],
                "devise": invoice.devise,
                "donnees_ocr": invoice.donnees_ocr,
                "date_creation": invoice.date_creation.isoformat(),
            }
            for invoice in [self.current, *self.history][:limite]
        ]


def test_amount_outlier_uses_population_zscore_and_marks_missing_checks():
    history = [
        _stored(1, "TP-001", 1800, "2026-11-01"),
        _stored(2, "TP-002", 2100, "2026-11-02"),
        _stored(3, "TP-003", 1900, "2026-11-03"),
        _stored(4, "TP-004", 2200, "2026-11-04"),
        _stored(5, "TP-005", 2000, "2026-11-05"),
    ]
    current = _stored(6, "TP-2026-245", 12500, "2026-12-09")
    service = FraudDetectionService(
        repository=FakeInvoiceRepository(current, history)
    )

    result = asyncio.run(service.analyser_facture(object(), facture_id=6))
    control = next(item for item in result.controles if item.controle == "montant")

    assert control.statut == StatutControle.ALERTE
    assert control.details["moyenne_historique"] == 2000
    assert control.details["ecart_type_population"] == 141.421
    assert control.details["z_score"] == 74.25
    assert result.score_risque == 20
    assert result.maximum_points_evalues == 20
    assert result.niveau_risque == NiveauRisque.INDETERMINE
    assert result.evaluation_complete is False
    assert result.blocage_effectif is False
    assert result.paiement_autorise_par_analyse is False
    assert any(item.controle == "rib_fournisseur" for item in result.controles)


def test_exact_duplicate_recommends_human_hold_without_claiming_payment_state():
    current = _stored(2, "TP-2026-245", 12500, "2026-12-09")
    duplicate = _stored(1, "tp2026/245", 12500, "2026-12-09")
    service = FraudDetectionService(
        repository=FakeInvoiceRepository(current, [duplicate])
    )

    result = asyncio.run(service.analyser_facture(object(), facture_id=2))

    assert len(result.doublons_potentiels) == 1
    assert result.doublons_potentiels[0].doublon_exact is True
    assert result.doublons_potentiels[0].statut_paiement == "inconnu"
    assert result.blocage_recommande is True
    assert result.blocage_effectif is False
    assert result.niveau_risque == NiveauRisque.ELEVE


def test_similar_invoice_is_a_review_candidate_not_an_exact_duplicate():
    current = _stored(2, "TP-2026-246", 12500, "2026-12-10")
    previous = _stored(1, "TP-2026-245", 12500, "2026-12-09")
    service = FraudDetectionService(
        repository=FakeInvoiceRepository(current, [previous])
    )

    result = asyncio.run(service.analyser_facture(object(), facture_id=2))

    assert len(result.doublons_potentiels) == 1
    assert result.doublons_potentiels[0].doublon_exact is False
    assert result.blocage_recommande is False
    assert any("factures similaires" in item for item in result.recommandations)


def test_inadequate_history_does_not_invent_zscore():
    current = _stored(2, "TP-2026-245", 12500, "2026-12-09")
    service = FraudDetectionService(
        repository=FakeInvoiceRepository(
            current,
            [_stored(1, "TP-001", 2000, "2026-11-01")],
        )
    )

    result = asyncio.run(service.analyser_facture(object(), facture_id=2))
    control = next(item for item in result.controles if item.controle == "montant")

    assert control.statut == StatutControle.DONNEES_INSUFFISANTES
    assert "z_score" not in control.details
    assert result.niveau_risque == NiveauRisque.INDETERMINE


def test_missing_invoice_is_reported_as_not_found():
    current = _stored(2, "TP-2026-245", 12500)
    service = FraudDetectionService(
        repository=FakeInvoiceRepository(current, [])
    )

    try:
        asyncio.run(service.analyser_facture(object(), facture_id=9))
    except LookupError as error:
        assert "9 introuvable" in str(error)
    else:
        raise AssertionError("Missing invoice should raise LookupError.")
