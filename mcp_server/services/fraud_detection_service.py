import unicodedata
from datetime import date
from difflib import SequenceMatcher
from statistics import fmean, pstdev

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from mcp_server.schemas.fraud_detection_schemas import (
    ConfigurationRisqueFacture,
    DoublonFacturePotentiel,
    NiveauRisque,
    ReponseAnalyseRisqueFacture,
    ResultatControleRisque,
    StatutControle,
)
from mcp_server.schemas.priorite_factures_schemas import FactureOCR
from mcp_server.config import settings
from mcp_server.services.facture_repository import (
    FactureEnregistree,
    facture_repository,
)


def _normaliser_numero(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return "".join(character for character in value if character.isalnum())


def _date_facture(enregistrement: dict) -> date | None:
    donnees = enregistrement.get("donnees_ocr") or {}
    valeur = donnees.get("date_facture")
    if valeur:
        try:
            return date.fromisoformat(str(valeur)[:10])
        except ValueError:
            return None
    date_creation = enregistrement.get("date_creation")
    if date_creation:
        try:
            return date.fromisoformat(str(date_creation)[:10])
        except ValueError:
            return None
    return None


class FraudDetectionService:
    def __init__(
        self,
        repository=facture_repository,
        configuration: ConfigurationRisqueFacture | None = None,
    ):
        self.repository = repository
        self.configuration = configuration or ConfigurationRisqueFacture.model_validate(
            settings.FRAUD_RISK_CONFIGURATION
        )

    async def analyser_facture(
        self,
        db: AsyncSession,
        facture_id: int,
    ) -> ReponseAnalyseRisqueFacture:
        enregistrement = await self.repository.obtenir(db, facture_id)
        if enregistrement is None:
            raise LookupError(f"Facture {facture_id} introuvable.")

        try:
            facture = FactureOCR.model_validate(enregistrement.donnees_ocr)
        except ValidationError as exc:
            raise ValueError(
                f"Les données OCR de la facture {facture_id} sont invalides."
            ) from exc

        nombre_historique = await self.repository.compter_historique_fournisseur(
            db,
            fournisseur=facture.fournisseur,
        )
        historique = await self.repository.historique_fournisseur(
            db,
            fournisseur=facture.fournisseur,
            limite=self.configuration.limite_historique,
        )
        historique = [
            item
            for item in historique
            if item["facture_id"] != facture_id
        ]
        historique_invalide = sum(
            1
            for item in historique
            if self._facture_historique_invalide(item)
        )

        doublons = self._rechercher_doublons(enregistrement, facture, historique)
        controle_doublons = self._controle_doublons(doublons)
        devise = (facture.devise or enregistrement.devise or "").upper()
        date_courante = facture.date_facture or _date_facture(
            {
                "donnees_ocr": enregistrement.donnees_ocr,
                "date_creation": enregistrement.date_creation,
            }
        )
        controle_montant = self._controle_montant(
            facture,
            historique,
            devise=devise,
            date_courante=date_courante,
        )
        controles = [
            self._controle_indisponible(
                "rib_fournisseur",
                "RIB",
                "Le dépôt ne contient pas de RIB fournisseur vérifié ni de "
                "RIB extrait de la facture à comparer.",
            ),
            controle_montant,
            controle_doublons,
            self._controle_indisponible(
                "fournisseur_recent",
                "Ancienneté du fournisseur",
                "Aucune fiche fournisseur avec dates de création/modification "
                "et coordonnées vérifiées n'est connectée.",
            ),
            self._controle_indisponible(
                "texte_suspect",
                "Texte de la facture",
                "Le texte OCR complet et les indicateurs linguistiques ne sont "
                "pas conservés dans le dépôt actuel.",
            ),
            self._controle_indisponible(
                "statut_paiement",
                "Paiement déjà exécuté",
                "Le statut de paiement n'est pas disponible pour les factures OCR.",
            ),
        ]

        historique_tronque = nombre_historique > self.configuration.limite_historique
        if historique_tronque:
            controles.append(
                ResultatControleRisque(
                    controle="volume_historique",
                    statut=StatutControle.ALERTE,
                    resume="L'analyse statistique et la recherche de doublons "
                    "utilisent seulement les factures les plus récentes "
                    f"({self.configuration.limite_historique} maximum).",
                    details={
                        "factures_fournisseur_connues": nombre_historique,
                        "factures_utilisees": len(historique),
                    },
                )
            )
        if historique_invalide:
            controles.append(
                ResultatControleRisque(
                    controle="qualite_historique",
                    statut=StatutControle.DONNEES_INSUFFISANTES,
                    resume="Certaines factures historiques sont invalides et "
                    "n'ont pas pu être comparées.",
                    details={"factures_invalides": historique_invalide},
                )
            )

        points = sum(controle.points_risque for controle in controles)
        points = min(points, 100)
        points_max_evalues = min(
            sum(
                (
                    self.configuration.points_montant_renforce
                    if controle.controle == "montant"
                    else controle.points_risque
                )
                for controle in controles
                if controle.statut != StatutControle.INDISPONIBLE
                and controle.statut != StatutControle.DONNEES_INSUFFISANTES
            ),
            100,
        )
        evaluation_complete = all(
            controle.statut
            not in {
                StatutControle.INDISPONIBLE,
                StatutControle.DONNEES_INSUFFISANTES,
            }
            for controle in controles
        ) and not historique_tronque
        doublon_exact = any(doublon.doublon_exact for doublon in doublons)
        if (
            doublon_exact
            or points >= self.configuration.seuil_risque_eleve
        ):
            niveau = NiveauRisque.ELEVE
        elif points >= self.configuration.seuil_risque_moyen:
            niveau = NiveauRisque.MOYEN
        elif evaluation_complete:
            niveau = NiveauRisque.FAIBLE
        else:
            niveau = NiveauRisque.INDETERMINE

        recommandations = []
        blocage_recommande = doublon_exact or (
            points >= self.configuration.seuil_risque_eleve
        )
        if doublon_exact:
            recommandations.append(
                "Suspendre la préparation de paiement et vérifier l'exemplaire "
                "déjà enregistré ainsi que son statut comptable."
            )
        elif doublons:
            recommandations.append(
                "Comparer les factures similaires détectées et confirmer "
                "qu'elles correspondent à des opérations distinctes."
            )
        if controle_montant.statut in {
            StatutControle.ALERTE,
            StatutControle.DONNEES_INSUFFISANTES,
        }:
            recommandations.append(
                "Comparer le montant au bon de commande, au bon de livraison "
                "et aux factures antérieures du fournisseur."
            )
        if not evaluation_complete:
            recommandations.append(
                "Compléter les contrôles indisponibles, notamment le RIB "
                "vérifié, le statut de paiement et le document original, avant "
                "toute décision."
            )
        if not recommandations:
            recommandations.append(
                "Aucune anomalie n'a été détectée dans les contrôles disponibles; "
                "cela ne vaut ni validation de facture ni autorisation de paiement."
            )

        avertissements = [
            "L'historique utilisé provient des factures OCR enregistrées, pas "
            "des paiements exécutés; il ne représente donc pas nécessairement "
            "les montants réellement payés.",
            "Le score est un indice de contrôle, pas une probabilité de fraude.",
            "Cette analyse ne modifie aucun statut, ne bloque pas effectivement "
            "un virement et n'autorise aucun paiement.",
        ]
        if historique_tronque:
            avertissements.append(
                "L'historique est tronqué; l'absence de doublon ne garantit "
                "pas qu'il n'en existe aucun dans les données plus anciennes."
            )
        if historique_invalide:
            avertissements.append(
                f"{historique_invalide} facture(s) historique(s) invalide(s) "
                "ont été ignorées."
            )

        return ReponseAnalyseRisqueFacture(
            facture_id=enregistrement.id,
            numero_facture=facture.numero_facture,
            fournisseur=facture.fournisseur,
            montant_ttc=facture.montant_ttc,
            devise=devise or "INCONNUE",
            score_risque=points,
            maximum_points_evalues=points_max_evalues,
            niveau_risque=niveau,
            evaluation_complete=evaluation_complete,
            controles=controles,
            doublons_potentiels=doublons,
            statut_paiement="inconnu",
            blocage_recommande=blocage_recommande,
            blocage_effectif=False,
            paiement_autorise_par_analyse=False,
            recommandations=recommandations,
            avertissements=avertissements,
        )

    @staticmethod
    def _controle_indisponible(
        nom: str,
        label: str,
        explication: str,
    ) -> ResultatControleRisque:
        return ResultatControleRisque(
            controle=nom,
            statut=StatutControle.INDISPONIBLE,
            resume=f"{label} non vérifié. {explication}",
        )

    @staticmethod
    def _facture_historique_invalide(item: dict) -> bool:
        try:
            FactureOCR.model_validate(item["donnees_ocr"])
        except (KeyError, ValidationError, TypeError):
            return True
        return False

    def _controle_montant(
        self,
        facture: FactureOCR,
        historique: list[dict],
        devise: str,
        date_courante: date | None,
    ) -> ResultatControleRisque:
        montants = []
        factures_invalides = 0

        for item in historique:
            try:
                precedente = FactureOCR.model_validate(item["donnees_ocr"])
            except (KeyError, ValidationError, TypeError):
                factures_invalides += 1
                continue
            devise_precedente = (
                precedente.devise or item.get("devise") or ""
            ).upper()
            if devise_precedente != devise:
                continue
            date_precedente = precedente.date_facture or _date_facture(item)
            if (
                date_courante is not None
                and date_precedente is not None
                and date_precedente > date_courante
            ):
                continue
            montants.append(precedente.montant_ttc)

        details = {
            "devise": devise or None,
            "nombre_factures_historique": len(montants),
            "minimum_requis": self.configuration.minimum_factures_historique,
            "methode_ecart_type": "population",
        }
        if len(montants) < self.configuration.minimum_factures_historique:
            details["factures_ocr_invalides_ignorees"] = factures_invalides
            return ResultatControleRisque(
                controle="montant",
                statut=StatutControle.DONNEES_INSUFFISANTES,
                resume="Historique insuffisant pour calculer un Z-score fiable.",
                details=details,
            )

        moyenne = fmean(montants)
        ecart_type = pstdev(montants)
        if ecart_type == 0:
            z_score = 0.0 if facture.montant_ttc == moyenne else None
            anomalie = facture.montant_ttc != moyenne
        else:
            z_score = (facture.montant_ttc - moyenne) / ecart_type
            anomalie = abs(z_score) >= self.configuration.zscore_surveillance

        points = 0
        if z_score is None and anomalie:
            points = self.configuration.points_montant_renforce
        elif z_score is not None and abs(z_score) >= self.configuration.zscore_renforce:
            points = self.configuration.points_montant_renforce
        elif z_score is not None and abs(z_score) >= self.configuration.zscore_surveillance:
            points = self.configuration.points_montant_surveillance

        details.update(
            {
                "moyenne_historique": round(moyenne, 3),
                "ecart_type_population": round(ecart_type, 3),
                "z_score": round(z_score, 2) if z_score is not None else None,
                "montant_anormal": anomalie,
                "seuil_surveillance": self.configuration.zscore_surveillance,
                "seuil_renforce": self.configuration.zscore_renforce,
                "factures_ocr_invalides_ignorees": factures_invalides,
            }
        )
        if anomalie:
            return ResultatControleRisque(
                controle="montant",
                statut=StatutControle.ALERTE,
                resume="Le montant s'écarte des montants des factures OCR "
                "antérieures de même devise.",
                points_risque=points,
                details=details,
            )
        return ResultatControleRisque(
            controle="montant",
            statut=StatutControle.CONFORME,
            resume="Aucun écart statistique important dans l'historique OCR disponible.",
            details=details,
        )

    def _rechercher_doublons(
        self,
        enregistrement: FactureEnregistree,
        facture: FactureOCR,
        historique: list[dict],
    ) -> list[DoublonFacturePotentiel]:
        numero_courant = _normaliser_numero(facture.numero_facture)
        date_courante = facture.date_facture or _date_facture(
            {
                "donnees_ocr": facture.model_dump(mode="json"),
                "date_creation": enregistrement.date_creation,
            }
        )
        devise_courante = (
            facture.devise or enregistrement.devise or ""
        ).upper()
        resultats = []

        for item in historique:
            try:
                precedente = FactureOCR.model_validate(item["donnees_ocr"])
            except (KeyError, ValidationError, TypeError):
                continue

            numero_precedent = _normaliser_numero(precedente.numero_facture)
            similarite = SequenceMatcher(
                a=numero_courant,
                b=numero_precedent,
            ).ratio()
            devise_precedente = (precedente.devise or item.get("devise") or "").upper()
            montant_proche = (
                devise_courante == devise_precedente
                and abs(precedente.montant_ttc - facture.montant_ttc)
                <= max(facture.montant_ttc, 1)
                * self.configuration.tolerance_montant_doublon_pct
                / 100
            )
            date_precedente = precedente.date_facture or _date_facture(item)
            dates_proches = (
                date_courante is not None
                and date_precedente is not None
                and abs((date_courante - date_precedente).days)
                <= self.configuration.ecart_dates_doublon_jours
            )
            numero_identique = bool(numero_courant) and numero_courant == numero_precedent
            doublon_exact = (
                numero_identique
                and montant_proche
                and devise_courante == devise_precedente
            )
            indice_similaire = similarite >= self.configuration.similarite_numero_doublon
            nombre_signaux = sum(
                (indice_similaire, montant_proche, dates_proches)
            )
            candidat_probable = not doublon_exact and nombre_signaux >= 2
            if not doublon_exact and not candidat_probable:
                continue

            resultats.append(
                DoublonFacturePotentiel(
                    facture_id=item["facture_id"],
                    numero_facture=precedente.numero_facture,
                    date_facture=(
                        date_precedente.isoformat()
                        if date_precedente
                        else None
                    ),
                    montant_ttc=precedente.montant_ttc,
                    devise=devise_precedente or None,
                    similarite_numero=round(similarite, 3),
                    meme_montant=montant_proche,
                    date_proche=dates_proches,
                    doublon_exact=doublon_exact,
                    statut_paiement="inconnu",
                )
            )

        resultats.sort(
            key=lambda resultat: (
                not resultat.doublon_exact,
                -resultat.similarite_numero,
                resultat.facture_id,
            )
        )
        return resultats[:20]

    @staticmethod
    def _controle_doublons(
        doublons: list[DoublonFacturePotentiel],
    ) -> ResultatControleRisque:
        doublons_exacts = [
            doublon for doublon in doublons if doublon.doublon_exact
        ]
        if doublons_exacts:
            return ResultatControleRisque(
                controle="doublons",
                statut=StatutControle.ALERTE,
                resume="Une facture déjà enregistrée a le même fournisseur, "
                "numéro normalisé, montant et devise.",
                details={
                    "nombre_doublons_exacts": len(doublons_exacts),
                    "factures_correspondantes": [
                        doublon.facture_id for doublon in doublons_exacts
                    ],
                },
            )
        if doublons:
            return ResultatControleRisque(
                controle="doublons",
                statut=StatutControle.ALERTE,
                resume="Des factures similaires existent; vérification humaine "
                "requise avant toute décision.",
                details={
                    "nombre_candidats": len(doublons),
                    "factures_correspondantes": [
                        doublon.facture_id for doublon in doublons
                    ],
                },
            )
        return ResultatControleRisque(
            controle="doublons",
            statut=StatutControle.CONFORME,
            resume="Aucun doublon correspondant dans l'historique interrogé.",
        )


fraud_detection_service = FraudDetectionService()
