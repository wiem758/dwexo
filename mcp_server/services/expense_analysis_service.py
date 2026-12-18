from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from mcp_server.schemas.expense_analysis_schemas import (
    ReponseEvolutionDepenses,
)
from mcp_server.schemas.priorite_factures_schemas import FactureOCR
from mcp_server.services.facture_repository import facture_repository


def analyser_evolution_depenses(
    factures: list[dict[str, Any]],
    jours: int = 30,
    date_reference: date | None = None,
) -> dict[str, Any]:
    if not 7 <= jours <= 365:
        raise ValueError("La période doit être comprise entre 7 et 365 jours.")

    aujourd_hui = date_reference or date.today()
    debut_actuel = aujourd_hui - timedelta(days=jours - 1)
    fin_precedent = debut_actuel - timedelta(days=1)
    debut_precedent = fin_precedent - timedelta(days=jours - 1)

    totaux: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {
            "actuel": 0.0,
            "precedent": 0.0,
            "factures_actuelles": 0,
            "factures_precedentes": 0,
        }
    )
    fournisseurs: dict[tuple[str, str], dict[str, Any]] = {}
    factures_illisibles = 0

    for enregistrement in factures:
        try:
            facture = FactureOCR.model_validate(enregistrement["donnees_ocr"])
            date_facture = facture.date_facture
            if date_facture is None:
                date_creation = enregistrement.get("date_creation")
                if not date_creation:
                    factures_illisibles += 1
                    continue
                date_facture = date.fromisoformat(str(date_creation)[:10])
        except (KeyError, TypeError, ValueError, ValidationError):
            factures_illisibles += 1
            continue

        if debut_actuel <= date_facture <= aujourd_hui:
            periode = "actuel"
        elif debut_precedent <= date_facture <= fin_precedent:
            periode = "precedent"
        else:
            continue

        devise = (facture.devise or enregistrement.get("devise") or "").upper()
        devise = devise or "NON_RENSEIGNEE"
        totaux[devise][periode] += facture.montant_ttc
        compte_facture = (
            "factures_actuelles"
            if periode == "actuel"
            else "factures_precedentes"
        )
        totaux[devise][compte_facture] += 1

        cle_fournisseur = (devise, facture.fournisseur.casefold())
        if cle_fournisseur not in fournisseurs:
            fournisseurs[cle_fournisseur] = {
                "fournisseur": facture.fournisseur,
                "devise": devise,
                "actuel": 0.0,
                "precedent": 0.0,
                "factures_actuelles": 0,
                "factures_precedentes": 0,
            }
        fournisseur = fournisseurs[cle_fournisseur]
        fournisseur[periode] += facture.montant_ttc
        fournisseur[
            "factures_actuelles"
            if periode == "actuel"
            else "factures_precedentes"
        ] += 1

    evolutions = []
    for devise, montants in sorted(totaux.items()):
        actuel = round(montants["actuel"], 3)
        precedent = round(montants["precedent"], 3)
        variation = round(actuel - precedent, 3)
        fournisseurs_en_hausse = []
        for (devise_fournisseur, _), donnees in fournisseurs.items():
            if (
                devise_fournisseur != devise
                or donnees["actuel"] <= donnees["precedent"]
            ):
                continue
            montant_actuel = round(donnees["actuel"], 3)
            montant_precedent = round(donnees["precedent"], 3)
            fournisseurs_en_hausse.append(
                {
                    "fournisseur": donnees["fournisseur"],
                    "montant_actuel": montant_actuel,
                    "montant_precedent": montant_precedent,
                    "montant_moyen_par_facture_actuel": (
                        round(
                            montant_actuel / donnees["factures_actuelles"],
                            3,
                        )
                        if donnees["factures_actuelles"]
                        else None
                    ),
                    "montant_moyen_par_facture_precedent": (
                        round(
                            montant_precedent / donnees["factures_precedentes"],
                            3,
                        )
                        if donnees["factures_precedentes"]
                        else None
                    ),
                    "variation": round(montant_actuel - montant_precedent, 3),
                    "variation_pct": (
                        round(
                            (montant_actuel - montant_precedent)
                            / montant_precedent
                            * 100,
                            2,
                        )
                        if montant_precedent
                        else None
                    ),
                    "factures_actuelles": donnees["factures_actuelles"],
                    "factures_precedentes": donnees["factures_precedentes"],
                }
            )
        fournisseurs_en_hausse.sort(
            key=lambda item: item["variation"],
            reverse=True,
        )
        evolutions.append(
            {
                "devise": devise,
                "montant_actuel": actuel,
                "montant_precedent": precedent,
                "montant_moyen_par_facture_actuel": (
                    round(actuel / montants["factures_actuelles"], 3)
                    if montants["factures_actuelles"]
                    else None
                ),
                "montant_moyen_par_facture_precedent": (
                    round(precedent / montants["factures_precedentes"], 3)
                    if montants["factures_precedentes"]
                    else None
                ),
                "variation": variation,
                "variation_pct": (
                    round(variation / precedent * 100, 2)
                    if precedent
                    else None
                ),
                "factures_actuelles": montants["factures_actuelles"],
                "factures_precedentes": montants["factures_precedentes"],
                "hausse": actuel > precedent,
                "fournisseurs_en_hausse": fournisseurs_en_hausse[:10],
            }
        )

    avertissements = [
        "Analyse calculée uniquement à partir des factures OCR enregistrées; "
        "elle ne couvre pas nécessairement toutes les dépenses DWEXO."
    ]
    if not evolutions:
        avertissements.append(
            "Aucune facture admissible n'a été trouvée sur les deux périodes."
        )
    if factures_illisibles:
        avertissements.append(
            f"{factures_illisibles} facture(s) ignorée(s), car leurs données "
            "ou dates sont absentes ou invalides."
        )
    avertissements.extend(
        [
            "Les montants des factures ne permettent pas de conclure à une "
            "hausse du prix unitaire sans détail des produits et quantités.",
            "Le plan de la société et les données de marché/web ne sont pas "
            "connectés; aucune comparaison n'a été effectuée avec ces sources.",
            "Une hausse chez un fournisseur est un signal à vérifier, pas une "
            "preuve de fraude ou d'irrégularité.",
        ]
    )

    return {
        "periode_actuelle": {
            "debut": debut_actuel.isoformat(),
            "fin": aujourd_hui.isoformat(),
        },
        "periode_precedente": {
            "debut": debut_precedent.isoformat(),
            "fin": fin_precedent.isoformat(),
        },
        "evolutions_par_devise": evolutions,
        "avertissements": avertissements,
    }


class ExpenseAnalysisService:
    async def analyser(
        self,
        db: AsyncSession,
        jours: int = 30,
        date_reference: date | None = None,
    ) -> ReponseEvolutionDepenses:
        if not 7 <= jours <= 365:
            raise ValueError("La période doit être comprise entre 7 et 365 jours.")

        aujourd_hui = date_reference or date.today()
        date_debut = aujourd_hui - timedelta(days=(2 * jours) - 1)
        factures = await facture_repository.lister_sur_periode(
            db,
            date_debut=date_debut,
            date_fin=aujourd_hui,
        )
        return ReponseEvolutionDepenses.model_validate(
            analyser_evolution_depenses(
                factures,
                jours=jours,
                date_reference=aujourd_hui,
            )
        )


expense_analysis_service = ExpenseAnalysisService()
