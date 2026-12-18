from decimal import Decimal, ROUND_HALF_UP

from pydantic import ValidationError

from mcp_server.schemas.foreign_currency_schemas import (
    FactureDeviseAnalyse,
    RapportFactureDevise,
    ScenarioChange,
    SourceAnalyseDevise,
    StatutFactureDevise,
    StatutSource,
)
from mcp_server.schemas.priorite_factures_schemas import FactureOCR
from mcp_server.services.facture_repository import facture_repository


CENTIME = Decimal("0.001")
VARIATIONS_SCENARIOS = (
    Decimal("-5"),
    Decimal("-2"),
    Decimal("0"),
    Decimal("2"),
    Decimal("5"),
)


def _decimal(value: float | int | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(CENTIME, rounding=ROUND_HALF_UP)


class ForeignCurrencyService:
    def __init__(self, repository=facture_repository):
        self.repository = repository

    async def analyser(
        self,
        db,
        facture_id: int,
        taux_actuel_tnd_pour_devise: Decimal | None = None,
        source_taux_saisie: str | None = None,
    ) -> RapportFactureDevise:
        if facture_id <= 0:
            raise ValueError("L'identifiant de facture doit être positif.")

        row = await self.repository.obtenir(db, facture_id)
        if row is None:
            raise LookupError("Facture introuvable.")

        try:
            facture = FactureOCR.model_validate(row.donnees_ocr)
        except (ValidationError, TypeError) as exc:
            raise LookupError(
                f"Données OCR invalides pour la facture {facture_id}: {exc}"
            ) from exc

        devise = facture.devise.upper() if facture.devise else None
        anomalies = []
        if devise is None:
            anomalies.append("Devise absente ou non confirmée.")
        elif devise == "TND":
            anomalies.append("Une facture en TND ne nécessite pas de conversion.")
        elif len(devise) != 3:
            anomalies.append("Code devise invalide.")

        if facture.date_echeance is None:
            anomalies.append("Date d'échéance absente.")
        if facture.montant_ttc <= 0:
            anomalies.append("Montant TTC invalide.")
        if facture.champs_a_verifier:
            anomalies.extend(
                f"OCR à vérifier: {champ}"
                for champ in facture.champs_a_verifier
            )

        if anomalies:
            statut = StatutFactureDevise.REFUSEE
        elif (facture.confiance_ocr or 0) < 0.90:
            statut = StatutFactureDevise.A_VERIFIER
        else:
            statut = StatutFactureDevise.ANALYSABLE

        facture_analyse = FactureDeviseAnalyse(
            facture_id=facture_id,
            numero_facture=facture.numero_facture,
            fournisseur=facture.fournisseur,
            date_facture=facture.date_facture,
            date_echeance=facture.date_echeance,
            montant_devise=_decimal(facture.montant_ttc),
            devise=devise or "ZZZ",
            remise_anticipee_devise=_decimal(facture.remise_anticipee),
            confiance_ocr=facture.confiance_ocr,
            champs_a_verifier=facture.champs_a_verifier,
            statut=statut,
            anomalies=anomalies,
        )

        taux = (
            _decimal(taux_actuel_tnd_pour_devise)
            if taux_actuel_tnd_pour_devise is not None
            else None
        )
        source_taux = source_taux_saisie.strip() if source_taux_saisie else None
        scenarii = []
        cout_actuel = None
        escompte = _decimal(facture.remise_anticipee)

        if statut == StatutFactureDevise.ANALYSABLE and taux is not None:
            montant_devise = facture_analyse.montant_devise
            montant_apres_escompte = montant_devise
            if escompte is not None:
                montant_apres_escompte = montant_devise - escompte

            cout_base = _decimal(montant_apres_escompte * taux)
            cout_actuel = cout_base
            for variation in VARIATIONS_SCENARIOS:
                taux_scenario = _decimal(
                    taux * (Decimal("1") + variation / Decimal("100"))
                )
                montant_tnd = _decimal(
                    montant_apres_escompte * taux_scenario
                )
                ecart = _decimal(montant_tnd - cout_base)
                scenarii.append(
                    ScenarioChange(
                        nom={
                            Decimal("-5"): "Devise -5 %",
                            Decimal("-2"): "Devise -2 %",
                            Decimal("0"): "Paiement selon taux saisi",
                            Decimal("2"): "Devise +2 %",
                            Decimal("5"): "Devise +5 %",
                        }[variation],
                        variation_pct=variation,
                        taux_tnd_pour_devise=taux_scenario,
                        montant_tnd=montant_tnd,
                        ecart_tnd_vs_base=ecart,
                    )
                )
        elif taux is not None and source_taux is not None:
            anomalies.append(
                "Le taux saisi n'est pas utilisé tant que la facture n'est "
                "pas analysable."
            )

        indisponible = lambda explication: SourceAnalyseDevise(
            statut=StatutSource.NON_DISPONIBLE,
            explication=explication,
        )

        escompte_tnd = None
        if escompte is not None and taux is not None:
            escompte_tnd = _decimal(escompte * taux)

        return RapportFactureDevise(
            facture=facture_analyse,
            taux_bct_du_jour=indisponible(
                "Aucun outil BCT confirmé ou taux externe n'est connecté."
            ),
            historique_taux_bct=indisponible(
                "L'historique des taux BCT n'est pas disponible."
            ),
            contexte_marche_web=indisponible(
                "Aucun outil de recherche web vérifié n'est connecté."
            ),
            ecarts_change_passes=indisponible(
                "Les taux à la facture et au paiement des paiements passés "
                "ne sont pas disponibles."
            ),
            tresorerie=indisponible(
                "Le solde réel de trésorerie n'est pas disponible."
            ),
            previsions_tresorerie=indisponible(
                "Aucune prévision de trésorerie n'est calculée sans soldes "
                "réels validés."
            ),
            iban_fournisseur=indisponible(
                "Aucun IBAN fournisseur confirmé n'est disponible."
            ),
            taux_utilise_simulation=taux,
            source_taux_simulation=(
                source_taux
                if taux is not None
                else None
            ),
            scenarii=scenarii,
            montant_escompte_devise=escompte,
            montant_escompte_tnd=escompte_tnd,
            cout_actuel_tnd=cout_actuel,
            avertissements=[
                "Le taux saisi est une donnée fournie pour simulation; "
                "il ne représente pas un taux BCT ni le taux bancaire final.",
                "Les scénarios ±2 % et ±5 % sont des hypothèses configurées "
                "et ne constituent pas une prévision.",
                "Aucune recommandation de paiement, aucun ordre ni aucune "
                "action bancaire n'est exécuté.",
            ],
        )


foreign_currency_service = ForeignCurrencyService()
