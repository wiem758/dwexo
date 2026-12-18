from decimal import Decimal, ROUND_HALF_UP

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from mcp_server.schemas.prepayment_invoice_schemas import (
    ControleCommande,
    ControleDoublon,
    ControleLivraison,
    ControleMontants,
    DemandeControleAvantPaiement,
    ProjetOrdrePaiement,
    RapportControleAvantPaiement,
    StatutControleFacture,
    StatutPrepaiement,
)
from mcp_server.schemas.priorite_factures_schemas import FactureOCR
from mcp_server.services.facture_repository import facture_repository
from mcp_server.services.fraud_detection_service import fraud_detection_service


CENTIME = Decimal("0.001")


def _decimal(value: float | int | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(CENTIME, rounding=ROUND_HALF_UP)


class PrepaymentInvoiceService:
    def __init__(
        self,
        repository=facture_repository,
        duplicate_service=fraud_detection_service,
    ):
        self.repository = repository
        self.duplicate_service = duplicate_service

    async def controler(
        self,
        db: AsyncSession,
        demande: DemandeControleAvantPaiement,
    ) -> RapportControleAvantPaiement:
        enregistrement = await self.repository.obtenir(db, demande.facture_id)
        if enregistrement is None:
            raise LookupError(f"Facture {demande.facture_id} introuvable.")

        try:
            facture = FactureOCR.model_validate(enregistrement.donnees_ocr)
        except (ValidationError, TypeError) as exc:
            raise ValueError(
                f"Les données OCR de la facture {demande.facture_id} "
                "sont invalides."
            ) from exc

        devise = (
            facture.devise
            or enregistrement.devise
            or ""
        ).upper() or "UNKNOWN"
        montant_ht = _decimal(facture.montant_ht)
        montant_tva = _decimal(facture.montant_tva)
        montant_ttc = _decimal(facture.montant_ttc)
        timbre = _decimal(demande.timbre_fiscal)
        taux_tva = _decimal(demande.taux_tva_pct)

        tva_calculee = None
        ttc_calcule = None
        ecart_tva = None
        ecart_ttc = None
        anomalies_montants = []

        if montant_ht is None:
            anomalies_montants.append("Montant HT absent.")
        if montant_tva is None:
            anomalies_montants.append("Montant TVA absent.")
        if montant_ttc is None:
            anomalies_montants.append("Montant TTC absent.")
        if taux_tva is None:
            anomalies_montants.append(
                "Taux de TVA validé absent ou non fourni."
            )
        if timbre is None:
            anomalies_montants.append(
                "Timbre fiscal absent ou non vérifié."
            )

        if montant_ht is not None and taux_tva is not None:
            tva_calculee = _decimal(montant_ht * taux_tva / Decimal("100"))
            if montant_tva is not None:
                ecart_tva = _decimal(montant_tva - tva_calculee)
                if abs(ecart_tva) > Decimal("0.010"):
                    anomalies_montants.append(
                        f"TVA différente de la valeur calculée "
                        f"({ecart_tva} {devise})."
                    )

        if (
            montant_ht is not None
            and montant_tva is not None
            and timbre is not None
        ):
            ttc_calcule = _decimal(
                montant_ht
                + montant_tva
                + timbre
            )
            ecart_ttc = (
                _decimal(montant_ttc - ttc_calcule)
                if montant_ttc is not None
                else None
            )
            if ecart_ttc is not None and abs(ecart_ttc) > Decimal("0.010"):
                anomalies_montants.append(
                    f"TTC différent du TTC recalculé "
                    f"({ecart_ttc} {devise})."
                )

        if anomalies_montants:
            statut_montants = (
                StatutControleFacture.A_VERIFIER
                if "absent" in " ".join(anomalies_montants).lower()
                else StatutControleFacture.ANOMALIE
            )
            explication_montants = " ".join(anomalies_montants)
        else:
            statut_montants = StatutControleFacture.CONFORME
            explication_montants = (
                "Montant HT, TVA et TTC cohérents avec les données fournies."
            )

        controle_montants = ControleMontants(
            statut=statut_montants,
            montant_ht=montant_ht,
            montant_tva=montant_tva,
            timbre_fiscal=timbre,
            montant_ttc=montant_ttc,
            tva_calculee=tva_calculee,
            ttc_calcule=ttc_calcule,
            ecart_tva=ecart_tva,
            ecart_ttc=ecart_ttc,
            explication=explication_montants,
        )

        risque = await self.duplicate_service.analyser_facture(
            db=db,
            facture_id=demande.facture_id,
        )
        doublons = getattr(risque, "doublons_potentiels", [])
        exact = any(doublon.doublon_exact for doublon in doublons)
        if exact:
            statut_doublon = StatutControleFacture.ANOMALIE
            explication_doublon = (
                "Une facture identique ou normalisée semble déjà enregistrée."
            )
        elif doublons:
            statut_doublon = StatutControleFacture.A_VERIFIER
            explication_doublon = (
                f"{len(doublons)} facture(s) similaire(s) à vérifier."
            )
        else:
            statut_doublon = StatutControleFacture.CONFORME
            explication_doublon = "Aucun doublon exact ou probable trouvé."

        controle_doublon = ControleDoublon(
            statut=statut_doublon,
            doublon_exact=exact,
            nombres_similaires=len(doublons),
            explication=explication_doublon,
        )

        correspondances_commande = []
        anomalies_commande = []
        if demande.lignes_commande and demande.lignes_facture:
            commande = {
                (
                    ligne.reference_produit
                    or ligne.designation.casefold()
                ): ligne
                for ligne in demande.lignes_commande
            }
            for ligne in demande.lignes_facture:
                cle = (
                    ligne.reference_produit
                    or ligne.designation.casefold()
                )
                ligne_commande = commande.get(cle)
                if ligne_commande is None:
                    anomalies_commande.append(
                        f"{ligne.designation}: article absent du bon de commande."
                    )
                    continue
                if ligne.quantite > ligne_commande.quantite:
                    anomalies_commande.append(
                        f"{ligne.designation}: quantité facturée "
                        f"{ligne.quantite}, commande {ligne_commande.quantite}."
                    )
                if (
                    abs(ligne.prix_unitaire_ht - ligne_commande.prix_unitaire_ht)
                    > Decimal("0.001")
                ):
                    anomalies_commande.append(
                        f"{ligne.designation}: prix unitaire facturé "
                        f"{ligne.prix_unitaire_ht}, commande "
                        f"{ligne_commande.prix_unitaire_ht}."
                    )
                if not anomalies_commande:
                    correspondances_commande.append(
                        f"{ligne.designation}: quantité et prix cohérents."
                    )
            statut_commmande = (
                StatutControleFacture.ANOMALIE
                if anomalies_commande
                else StatutControleFacture.CONFORME
            )
            explication_commmande = (
                "Comparaison avec les lignes du bon de commande fournies."
            )
        else:
            statut_commmande = StatutControleFacture.INDISPONIBLE
            explication_commmande = (
                "Aucun bon de commande vérifié n'est connecté ou fourni."
            )

        controle_commande = ControleCommande(
            statut=statut_commmande,
            correspondances=correspondances_commande,
            anomalies=anomalies_commande,
            explication=explication_commmande,
        )

        correspondances_livraison = []
        anomalies_livraison = []
        if demande.lignes_livraison and demande.lignes_facture:
            livraisons = {
                (
                    ligne.reference_produit
                    or ligne.designation.casefold()
                ): ligne
                for ligne in demande.lignes_livraison
            }
            for ligne in demande.lignes_facture:
                cle = (
                    ligne.reference_produit
                    or ligne.designation.casefold()
                )
                livraison = livraisons.get(cle)
                if livraison is None:
                    anomalies_livraison.append(
                        f"{ligne.designation}: aucune livraison enregistrée."
                    )
                elif ligne.quantite > livraison.quantite_livree:
                    anomalies_livraison.append(
                        f"{ligne.designation}: facturée {ligne.quantite}, "
                        f"livrée {livraison.quantite_livree}."
                    )
                else:
                    correspondances_livraison.append(
                        f"{ligne.designation}: quantité livrée suffisante."
                    )
            statut_livraison = (
                StatutControleFacture.ANOMALIE
                if anomalies_livraison
                else StatutControleFacture.CONFORME
            )
            explication_livraison = (
                "Comparaison avec les réceptions fournies."
            )
        else:
            statut_livraison = StatutControleFacture.INDISPONIBLE
            explication_livraison = (
                "Aucun bon de livraison ou reçu de réception vérifié "
                "n'est connecté ou fourni."
            )

        controle_livraison = ControleLivraison(
            statut=statut_livraison,
            correspondances=correspondances_livraison,
            anomalies=anomalies_livraison,
            explication=explication_livraison,
        )

        controles_rejet = (
            statut_montants == StatutControleFacture.ANOMALIE
            or exact
            or statut_commmande == StatutControleFacture.ANOMALIE
            or statut_livraison == StatutControleFacture.ANOMALIE
        )
        controles_indisponibles = (
            statut_montants in {
                StatutControleFacture.A_VERIFIER,
                StatutControleFacture.INDISPONIBLE,
            }
            or statut_commmande == StatutControleFacture.INDISPONIBLE
            or statut_livraison == StatutControleFacture.INDISPONIBLE
        )

        if controles_rejet:
            statut_prepaiment = StatutPrepaiement.BLOQUE
        elif controles_indisponibles:
            statut_prepaiment = StatutPrepaiement.A_VALIDER
        else:
            statut_prepaiment = StatutPrepaiement.A_VALIDER

        projet = ProjetOrdrePaiement(
            fournisseur=facture.fournisseur,
            numero_facture=facture.numero_facture,
            montant_ttc=montant_ttc or Decimal("0"),
            devise=devise,
            date_echeance=facture.date_echeance,
            statut="non_prepare",
        )

        recommandations = []
        if exact:
            recommandations.append(
                "Suspendre toute préparation et vérifier le facture déjà enregistrée."
            )
        if anomalies_montants:
            recommandations.extend(anomalies_montants)
        if anomalies_commande:
            recommandations.extend(anomalies_commande)
        if anomalies_livraison:
            recommandations.extend(anomalies_livraison)
        recommandations.append(
            "Faire valider toute anomalie ou donnée manquante par le responsable."
        )

        return RapportControleAvantPaiement(
            facture_id=demande.facture_id,
            fournisseur=facture.fournisseur,
            numero_facture=facture.numero_facture,
            devise=devise,
            date_echeance=facture.date_echeance,
            montant_ttc=montant_ttc or Decimal("0"),
            controle_montants=controle_montants,
            controle_doublon=controle_doublon,
            controle_commande=controle_commande,
            controle_livraison=controle_livraison,
            statut_paiement_preparation=statut_prepaiment,
            projet_ordre_paiement=projet,
            blocage_effectif=controles_rejet,
            paiement_execute=False,
            recommandations=recommandations,
            avertissements=[
                "Les taux fiscaux fournis doivent être validés par l'entreprise "
                "ou le comptable.",
                "La présence d'une livraison ou d'une commande n'est confirmée "
                "que si des données vérifiées sont fournies.",
                "Aucun paiement, virement ou décaissement n'est exécuté.",
                "Aucune approbation humaine n'est implicite.",
            ],
        )


prepayment_invoice_service = PrepaymentInvoiceService()
