from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from mcp_server.schemas.budget_variance_schemas import (
    DemandeAnalyseBudget,
    EcartCategorie,
    EcartDepartement,
    RapportEcartsBudget,
    SourceBudget,
    StatutSourceBudget,
)


CENTIME = Decimal("0.001")
CENT_POURCENT = Decimal("0.01")


def _decimal(value: Decimal) -> Decimal:
    return value.quantize(CENTIME, rounding=ROUND_HALF_UP)


def _ecart(budget: Decimal, reel: Decimal) -> tuple[Decimal, Decimal | None]:
    ecart = _decimal(reel - budget)
    pct = (
        (ecart / budget * Decimal("100")).quantize(
            CENT_POURCENT,
            rounding=ROUND_HALF_UP,
        )
        if budget != 0
        else None
    )
    return ecart, pct


class BudgetVarianceService:
    def analyser(self, demande: DemandeAnalyseBudget) -> RapportEcartsBudget:
        debut = date(demande.annee, demande.mois, 1)
        fin = date(
            demande.annee,
            demande.mois,
            monthrange(demande.annee, demande.mois)[1],
        )

        budgets = {}
        for ligne in demande.budgets:
            cle = (ligne.departement.casefold(), ligne.devise)
            budgets[cle] = budgets.get(cle, Decimal("0")) + ligne.budget_prevu

        depenses = {}
        for ligne in demande.depenses:
            cle = (ligne.departement.casefold(), ligne.devise)
            depenses[cle] = (
                depenses.get(cle, Decimal("0")) + ligne.depense_reelle
            )

        departements = {}
        for cle, budget in budgets.items():
            nom, devise = cle
            departements.setdefault(
                (nom, devise),
                {
                    "nom": next(
                        (
                            ligne.departement
                            for ligne in demande.budgets
                            if ligne.departement.casefold() == nom
                            and ligne.devise == devise
                        ),
                        nom,
                    ),
                    "budget": budget,
                    "reel": Decimal("0"),
                },
            )
        for cle, reel in depenses.items():
            if cle not in departements:
                nom, devise = cle
                departements[cle] = {
                    "nom": next(
                        (
                            ligne.departement
                            for ligne in demande.depenses
                            if ligne.departement.casefold() == nom
                            and ligne.devise == devise
                        ),
                        nom,
                    ),
                    "budget": Decimal("0"),
                    "reel": reel,
                }
            else:
                departements[cle]["reel"] = reel

        ecarts = []
        for (_, devise), donnees in sorted(departements.items()):
            budget = _decimal(donnees["budget"])
            reel = _decimal(donnees["reel"])
            ecart, pct = _ecart(budget, reel)
            statut = (
                "depassement"
                if ecart > 0
                else "respecte"
                if ecart == 0
                else "sous_budget"
            )
            ecarts.append(
                EcartDepartement(
                    departement=donnees["nom"],
                    devise=devise,
                    budget_prevu=budget,
                    depense_reelle=reel,
                    ecart=ecart,
                    ecart_pct=pct,
                    statut=statut,
                )
            )

        ecarts_categories = []
        categories_by_key = defaultdict(lambda: {"budget": Decimal("0"), "reel": Decimal("0")})
        for ligne in demande.categories:
            cle = (
                ligne.departement,
                ligne.categorie,
                ligne.devise,
            )
            categories_by_key[cle]["budget"] += ligne.budget_prevu
            categories_by_key[cle]["reel"] += ligne.depense_reelle

        for (departement, categorie, devise), valeurs in sorted(
            categories_by_key.items()
        ):
            budget = _decimal(valeurs["budget"])
            reel = _decimal(valeurs["reel"])
            ecart, pct = _ecart(budget, reel)
            ecarts_categories.append(
                EcartCategorie(
                    departement=departement,
                    categorie=categorie,
                    devise=devise,
                    budget_prevu=budget,
                    depense_reelle=reel,
                    ecart=ecart,
                    ecart_pct=pct,
                )
            )

        budgets_disponibles = bool(demande.budgets)
        depenses_disponibles = bool(demande.depenses)
        avertissements = [
            "Les écarts sont calculés uniquement avec les données normalisées "
            "fournies à cette première version.",
            "Aucune cause de dépassement n'est déduite automatiquement.",
            "Un budget nul rend le pourcentage d'écart indéterminé.",
            "Aucun budget ni aucune dépense n'est modifié.",
        ]
        if not budgets_disponibles:
            avertissements.append(
                "Aucun budget DWEXO vérifié n'est disponible."
            )
        if not depenses_disponibles:
            avertissements.append(
                "Aucune dépense DWEXO vérifiée n'est disponible."
            )

        return RapportEcartsBudget(
            mois=demande.mois,
            annee=demande.annee,
            debut_periode=debut,
            fin_periode=fin,
            source_budgets=SourceBudget(
                statut=(
                    StatutSourceBudget.DISPONIBLE
                    if budgets_disponibles
                    else StatutSourceBudget.NON_DISPONIBLE
                ),
                explication=(
                    "Budgets normalisés fournis pour le calcul."
                    if budgets_disponibles
                    else "Aucun endpoint de budgets DWEXO confirmé."
                ),
            ),
            source_depenses=SourceBudget(
                statut=(
                    StatutSourceBudget.DISPONIBLE
                    if depenses_disponibles
                    else StatutSourceBudget.NON_DISPONIBLE
                ),
                explication=(
                    "Dépenses normalisées fournies pour le calcul."
                    if depenses_disponibles
                    else "Aucune source de dépenses DWEXO vérifiée."
                ),
            ),
            nombre_departements_analyses=len(ecarts),
            nombre_departements_en_depassement=sum(
                item.ecart > 0 for item in ecarts
            ),
            ecarts_departements=ecarts,
            ecarts_categories=ecarts_categories,
            avertissements=avertissements,
        )


budget_variance_service = BudgetVarianceService()
