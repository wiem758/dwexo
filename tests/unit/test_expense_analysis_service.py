from datetime import date

from mcp_server.services.expense_analysis_service import (
    analyser_evolution_depenses,
)


def _facture(
    numero: str,
    fournisseur: str,
    date_facture: str,
    montant: float,
    devise: str,
) -> dict:
    return {
        "date_creation": f"{date_facture}T12:00:00+00:00",
        "devise": devise,
        "donnees_ocr": {
            "numero_facture": numero,
            "fournisseur": fournisseur,
            "date_facture": date_facture,
            "montant_ttc": montant,
            "devise": devise,
        },
    }


def test_analyse_compares_equal_periods_by_currency_and_supplier():
    factures = [
        _facture("A-1", "Fournisseur A", "2026-02-01", 1000, "TND"),
        _facture("A-2", "Fournisseur A", "2026-03-01", 1200, "TND"),
        _facture("B-1", "Fournisseur B", "2026-02-05", 300, "EUR"),
        _facture("B-2", "Fournisseur B", "2026-03-05", 250, "EUR"),
        _facture("C-1", "Nouveau fournisseur", "2026-03-10", 50, "TND"),
    ]

    resultat = analyser_evolution_depenses(
        factures,
        jours=30,
        date_reference=date(2026, 3, 30),
    )

    par_devise = {
        evolution["devise"]: evolution
        for evolution in resultat["evolutions_par_devise"]
    }
    assert resultat["periode_precedente"] == {
        "debut": "2026-01-30",
        "fin": "2026-02-28",
    }
    assert par_devise["TND"]["variation"] == 250
    assert par_devise["TND"]["variation_pct"] == 25
    assert par_devise["TND"]["montant_moyen_par_facture_actuel"] == 625
    assert par_devise["TND"]["montant_moyen_par_facture_precedent"] == 1000
    assert par_devise["EUR"]["variation"] == -50
    assert par_devise["EUR"]["hausse"] is False
    assert par_devise["TND"]["fournisseurs_en_hausse"][0]["fournisseur"] == (
        "Fournisseur A"
    )
    nouveau = next(
        item
        for item in par_devise["TND"]["fournisseurs_en_hausse"]
        if item["fournisseur"] == "Nouveau fournisseur"
    )
    assert nouveau["variation_pct"] is None
    assert any("pas une preuve de fraude" in item for item in resultat["avertissements"])


def test_analyse_reports_invalid_invoice_data_and_period_bounds():
    resultat = analyser_evolution_depenses(
        [{"donnees_ocr": {"numero_facture": "invalide"}}],
        jours=7,
        date_reference=date(2026, 3, 30),
    )

    assert any("1 facture(s) ignorée(s)" in item for item in resultat["avertissements"])
    assert any("Aucune facture admissible" in item for item in resultat["avertissements"])
