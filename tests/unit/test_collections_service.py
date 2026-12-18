from datetime import date, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from mcp_server.schemas.collections_schemas import (
    ClientRecouvrement,
    DemandeAnalyseRecouvrement,
    FactureClientRecouvrement,
    HistoriquePaiementsClient,
    IndicateursDSO,
    NiveauRelance,
)
from mcp_server.services.collections_service import collections_service


AS_OF = date(2026, 3, 30)


def _client(**updates):
    values = {
        "client_id": "client-1",
        "nom": "Beton Sud",
        "historique": {
            "retard_moyen_jours": 76,
            "cheques_impayes_12_mois": 2,
            "promesses_non_tenues_12_mois": 2,
        },
        "date_derniere_relance": date(2026, 2, 23),
        "historique_relances_disponible": True,
        "canal_prefere": "email",
        "langue_preferee": "fr",
    }
    return ClientRecouvrement.model_validate({**values, **updates})


def _invoice(**updates):
    values = {
        "facture_id": "invoice-1",
        "client_id": "client-1",
        "numero_facture": "F-2031",
        "date_facture": date(2026, 1, 1),
        "date_echeance": date(2026, 1, 11),
        "devise": "TND",
        "montant_ttc": Decimal("62000"),
    }
    return FactureClientRecouvrement.model_validate({**values, **updates})


def test_service_calculates_aging_priority_and_dso_from_input_only():
    demande = DemandeAnalyseRecouvrement(
        date_analyse=AS_OF,
        clients=[_client()],
        factures=[_invoice()],
        indicateurs_dso=IndicateursDSO(
            duree_periode_jours=30,
            solde_clients_actuel_tnd=Decimal("94100"),
            chiffre_affaires_credit_actuel_tnd=Decimal("36200"),
            solde_clients_precedent_tnd=Decimal("54000"),
            chiffre_affaires_credit_precedent_tnd=Decimal("30000"),
        ),
    )

    resultat = collections_service.analyser(demande)
    classement = resultat.clients_classes[0]

    assert resultat.balance_agee_par_devise["TND"][3].tranche.value == "61_90_jours"
    assert resultat.total_en_retard_par_devise["TND"] == Decimal("62000.000")
    assert classement.client == "Beton Sud"
    assert classement.rang == 1
    assert classement.niveau_relance == NiveauRelance.CONTENTIEUX_A_VALIDER
    assert classement.factures[0].jours_retard == 78
    assert classement.balance_agee[3].montant == Decimal("62000.000")
    assert classement.sous_scores["retard"] == 86.67
    assert classement.sous_scores["montant"] == 100
    assert resultat.dso.dso_actuel_jours == 77.98
    assert resultat.dso.dso_precedent_jours == 54
    assert resultat.dso.variation_jours == 23.98


def test_service_excludes_incomplete_disputed_and_unmatched_invoices_from_contact():
    demande = DemandeAnalyseRecouvrement(
        date_analyse=AS_OF,
        clients=[_client()],
        factures=[
            _invoice(
                facture_id="missing-due",
                numero_facture="F-MISSING",
                date_echeance=None,
                montant_ttc=Decimal("1000"),
            ),
            _invoice(
                facture_id="disputed",
                numero_facture="F-DISPUTE",
                date_echeance=date(2026, 1, 1),
                montant_ttc=Decimal("2000"),
                litige_ouvert=True,
                notes_litige="Livraison contestée",
            ),
            _invoice(
                facture_id="unmatched",
                numero_facture="F-UNMATCHED",
                date_echeance=date(2026, 1, 1),
                montant_ttc=Decimal("3000"),
                paiement_probable_non_rapproche=True,
            ),
        ],
    )

    resultat = collections_service.analyser(demande)
    classement = resultat.clients_classes[0]

    assert resultat.nombre_factures_a_completer == 1
    assert classement.montant_total_du == Decimal("6000.000")
    assert classement.montant_eligible_relance == Decimal("0.000")
    assert classement.score_priorite is None
    assert classement.niveau_relance == NiveauRelance.RESOUDRE_LITIGE
    assert all(facture.relance_suspendue for facture in classement.factures)
    assert any("paiements probables" in warning for warning in resultat.avertissements)


def test_service_flags_mismatched_source_balance_and_currency_is_not_mixed():
    client = _client(client_id="client-eur", nom="Client EUR")
    facture = _invoice(
        client_id="client-eur",
        facture_id="invoice-eur",
        numero_facture="EUR-1",
        devise="EUR",
        montant_ttc=Decimal("500"),
        reste_a_payer_source=Decimal("400"),
    )
    demande = DemandeAnalyseRecouvrement(
        date_analyse=AS_OF,
        clients=[client],
        factures=[facture],
    )

    resultat = collections_service.analyser(demande)

    assert resultat.total_en_retard_par_devise["EUR"] == Decimal("500.000")
    assert resultat.clients_classes[0].sous_scores["montant"] is None
    assert resultat.clients_classes[0].factures[0].anomalie_reste_source is True
    assert any("conversion TND vérifiée" in warning for warning in resultat.clients_classes[0].avertissements)


def test_schema_rejects_duplicate_invoice_ids_and_overpaid_invoice():
    with pytest.raises(ValidationError, match="uniques"):
        DemandeAnalyseRecouvrement(
            date_analyse=AS_OF,
            clients=[_client()],
            factures=[
                _invoice(),
                _invoice(numero_facture="F-2032"),
            ],
        )

    with pytest.raises(ValidationError, match="dépassent le TTC"):
        _invoice(
            montant_ttc=Decimal("100"),
            montant_paye_rapproche=Decimal("60"),
            avoirs_imputes=Decimal("50"),
        )


def test_dso_is_not_fabricated_when_source_metrics_are_missing():
    demande = DemandeAnalyseRecouvrement(
        date_analyse=AS_OF,
        clients=[_client()],
        factures=[],
    )

    resultat = collections_service.analyser(demande)

    assert resultat.dso.dso_actuel_jours is None
    assert resultat.dso.dso_precedent_jours is None
    assert "non calculé" in resultat.dso.avertissement


@pytest.mark.parametrize(
    ("jours_retard", "niveau"),
    [
        (0, NiveauRelance.PREVENTIF),
        (1, NiveauRelance.AMICAL),
        (7, NiveauRelance.AMICAL),
        (8, NiveauRelance.FERME),
        (30, NiveauRelance.FERME),
        (31, NiveauRelance.ECHEANCIER),
        (45, NiveauRelance.ECHEANCIER),
        (46, NiveauRelance.MISE_EN_DEMEURE_A_VALIDER),
        (60, NiveauRelance.MISE_EN_DEMEURE_A_VALIDER),
        (61, NiveauRelance.CONTENTIEUX_A_VALIDER),
    ],
)
def test_escalation_boundaries_are_deterministic(jours_retard, niveau):
    facture = _invoice(
        date_echeance=AS_OF - timedelta(days=jours_retard),
    )
    demande = DemandeAnalyseRecouvrement(
        date_analyse=AS_OF,
        clients=[_client(instruments_impayes=[])],
        factures=[facture],
    )

    resultat = collections_service.analyser(demande)

    assert resultat.clients_classes[0].niveau_relance == niveau


def test_unallocated_credit_is_not_deducted_and_dual_supplier_is_flagged():
    facture = _invoice(avoirs_non_imputes=Decimal("500"))
    demande = DemandeAnalyseRecouvrement(
        date_analyse=AS_OF,
        clients=[_client(est_aussi_fournisseur=True)],
        factures=[facture],
    )

    resultat = collections_service.analyser(demande)
    classement = resultat.clients_classes[0]

    assert classement.montant_total_du == Decimal("62000.000")
    assert classement.factures[0].avoirs_non_imputes == Decimal("500.000")
    assert classement.est_aussi_fournisseur is True
    assert any("compensation" in reason for reason in classement.raisons)
    assert any("avoirs non imputés" in warning for warning in resultat.avertissements)
