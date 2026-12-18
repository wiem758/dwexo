import asyncio
from types import SimpleNamespace

from mcp_server.schemas.prepayment_invoice_schemas import (
    DemandeControleAvantPaiement,
)
from mcp_server.services.prepayment_invoice_service import (
    PrepaymentInvoiceService,
)


class FakeRepository:
    def __init__(self):
        self.row = SimpleNamespace(
            donnees_ocr={
                "numero_facture": "FAC-2026-015",
                "fournisseur": "ABC Informatique",
                "date_facture": "2026-12-10",
                "date_echeance": "2026-12-25",
                "montant_ht": 2000,
                "montant_tva": 380,
                "montant_ttc": 2381,
                "devise": "TND",
                "confiance_ocr": 0.99,
                "champs_a_verifier": [],
            },
            devise="TND",
        )

    async def obtenir(self, db, facture_id):
        return self.row if facture_id == 15 else None


class FakeDuplicateService:
    async def analyser_facture(self, db, facture_id):
        return SimpleNamespace(doublons_potentiels=[])


def test_prepayment_invoice_confirms_complete_supplied_controls():
    service = PrepaymentInvoiceService(
        repository=FakeRepository(),
        duplicate_service=FakeDuplicateService(),
    )
    demande = DemandeControleAvantPaiement(
        facture_id=15,
        taux_tva_pct="19",
        timbre_fiscal="1",
        lignes_commande=[
            {
                "designation": "Ordinateurs",
                "quantite": "2",
                "prix_unitaire_ht": "1000",
            }
        ],
        lignes_livraison=[
            {
                "designation": "Ordinateurs",
                "quantite_livree": "2",
            }
        ],
        lignes_facture=[
            {
                "designation": "Ordinateurs",
                "quantite": "2",
                "prix_unitaire_ht": "1000",
            }
        ],
    )

    report = asyncio.run(service.controler(object(), demande))

    assert report.controle_montants.tva_calculee == 380
    assert report.controle_montants.ttc_calcule == 2381
    assert report.controle_montants.ecart_ttc == 0
    assert report.controle_commande.statut.value == "conforme"
    assert report.controle_livraison.statut.value == "conforme"
    assert report.paiement_execute is False
    assert report.blocage_effectif is False


def test_prepayment_invoice_flags_missing_and_insufficient_delivery():
    service = PrepaymentInvoiceService(
        repository=FakeRepository(),
        duplicate_service=FakeDuplicateService(),
    )
    demande = DemandeControleAvantPaiement(
        facture_id=15,
        taux_tva_pct="19",
        timbre_fiscal="1",
        lignes_livraison=[
            {"designation": "Ordinateurs", "quantite_livree": "1"}
        ],
        lignes_facture=[
            {
                "designation": "Ordinateurs",
                "quantite": "2",
                "prix_unitaire_ht": "1000",
            }
        ],
    )

    report = asyncio.run(service.controler(object(), demande))

    assert report.controle_commande.statut.value == "indisponible"
    assert report.controle_livraison.statut.value == "anomalie"
    assert report.blocage_effectif is True
    assert report.statut_paiement_preparation.value == "bloque"
    assert report.paiement_execute is False
