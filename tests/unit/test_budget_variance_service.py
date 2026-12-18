from mcp_server.schemas.budget_variance_schemas import DemandeAnalyseBudget
from mcp_server.services.budget_variance_service import budget_variance_service


def test_budget_variance_calculates_department_and_category_gaps():
    demande = DemandeAnalyseBudget(
        mois=11,
        annee=2026,
        budgets=[
            {"departement": "Informatique", "budget_prevu": "10000", "devise": "TND"},
            {"departement": "Marketing", "budget_prevu": "8000", "devise": "TND"},
            {"departement": "RH", "budget_prevu": "5000", "devise": "TND"},
        ],
        depenses=[
            {"departement": "Informatique", "depense_reelle": "12000", "devise": "TND"},
            {"departement": "Marketing", "depense_reelle": "6500", "devise": "TND"},
            {"departement": "RH", "depense_reelle": "5500", "devise": "TND"},
        ],
        categories=[
            {
                "departement": "Informatique",
                "categorie": "Materiel informatique",
                "budget_prevu": "4000",
                "depense_reelle": "6000",
                "devise": "TND",
            }
        ],
    )

    report = budget_variance_service.analyser(demande)
    informatique = next(
        item for item in report.ecarts_departements
        if item.departement == "Informatique"
    )
    categorie = report.ecarts_categories[0]

    assert report.nombre_departements_analyses == 3
    assert report.nombre_departements_en_depassement == 2
    assert informatique.ecart == 2000
    assert informatique.ecart_pct == 20
    assert informatique.statut == "depassement"
    assert categorie.ecart == 2000
    assert categorie.ecart_pct == 50


def test_budget_variance_handles_missing_sources_and_zero_budget():
    demande = DemandeAnalyseBudget(
        mois=11,
        annee=2026,
        budgets=[
            {"departement": "Nouveau", "budget_prevu": "0", "devise": "TND"}
        ],
        depenses=[
            {"departement": "Nouveau", "depense_reelle": "500", "devise": "TND"}
        ],
    )

    report = budget_variance_service.analyser(demande)

    assert report.ecarts_departements[0].ecart == 500
    assert report.ecarts_departements[0].ecart_pct is None

    empty_report = budget_variance_service.analyser(
        DemandeAnalyseBudget(mois=11, annee=2026)
    )
    assert empty_report.source_budgets.statut.value == "not_available"
    assert empty_report.source_depenses.statut.value == "not_available"
    assert empty_report.nombre_departements_analyses == 0
