import json
from datetime import date

import httpx
from langchain_core.tools import tool

from mcp_server.config import settings
from mcp_server.schemas.priorite_factures_schemas import DemandeClassification
from mcp_server.services.database import AsyncSessionLocal
from mcp_server.services.facture_repository import facture_repository
from mcp_server.services.priorite_factures_service import (
    priorite_factures_service,
)


@tool
async def recuperer_factures(limite: int = 20) -> str:
    """Lit jusqu'à 50 factures OCR enregistrées, avec leurs identifiants."""
    if not 1 <= limite <= 50:
        raise ValueError("La limite doit être comprise entre 1 et 50.")

    async with AsyncSessionLocal() as db:
        factures = await facture_repository.lister_recentes(db, limite)

    return json.dumps(factures, ensure_ascii=False, default=str)


@tool
async def recuperer_historique_fournisseur(
    fournisseur: str,
    limite: int = 20,
) -> str:
    """Lit les anciennes factures enregistrées pour un fournisseur."""
    nom = fournisseur.strip()
    if not nom:
        raise ValueError("Le nom du fournisseur est obligatoire.")
    if not 1 <= limite <= 50:
        raise ValueError("La limite doit être comprise entre 1 et 50.")

    async with AsyncSessionLocal() as db:
        historique = await facture_repository.historique_fournisseur(
            db,
            fournisseur=nom,
            limite=limite,
        )

    return json.dumps(historique, ensure_ascii=False, default=str)


@tool
async def analyser_evolution_depenses(jours: int = 30) -> str:
    """Compare les dépenses de factures OCR sur deux périodes égales.

    Les périodes sont comparées par devise, avec les fournisseurs dont le
    montant facturé a augmenté. Cette analyse ne confirme pas une hausse de
    prix unitaire ou une fraude.
    """
    if not 7 <= jours <= 365:
        raise ValueError("La période doit être comprise entre 7 et 365 jours.")

    async with httpx.AsyncClient(
        base_url=settings.MCP_SERVER_URL,
        headers={"X-API-Key": settings.MCP_API_KEY},
        timeout=settings.HTTP_TIMEOUT,
    ) as client:
        response = await client.get(
            "/tools/depenses/evolution",
            params={"jours": jours},
        )
        response.raise_for_status()
        return json.dumps(response.json(), ensure_ascii=False)


@tool
async def analyser_risque_facture(facture_id: int) -> str:
    """Analyse les doublons potentiels et l'anomalie de montant d'une facture OCR.

    Ce contrôle n'approuve pas et ne bloque pas effectivement un paiement.
    Les vérifications RIB, statut de paiement, fiche fournisseur et texte brut
    sont signalées indisponibles tant que leurs sources ne sont pas connectées.
    """
    if facture_id <= 0:
        raise ValueError("L'identifiant de facture doit être positif.")

    async with httpx.AsyncClient(
        base_url=settings.MCP_SERVER_URL,
        headers={"X-API-Key": settings.MCP_API_KEY},
        timeout=settings.HTTP_TIMEOUT,
    ) as client:
        response = await client.get(
            f"/tools/risque-factures/{facture_id}/analyser",
        )
        response.raise_for_status()
        return json.dumps(response.json(), ensure_ascii=False)


@tool
async def preparer_declaration_tva(mois: int, annee: int) -> str:
    """Prépare un rapport fiscal partiel pour un mois à partir des achats OCR.

    Le rapport ne calcule pas la TVA collectée, la TVA légalement déductible,
    la TVA nette à payer ni la retenue à la source lorsque les données et règles
    validées ne sont pas connectées. Il ne dépose aucune déclaration.
    """
    if not 1 <= mois <= 12:
        raise ValueError("Le mois doit être compris entre 1 et 12.")
    if not 2000 <= annee <= 2100:
        raise ValueError("L'année doit être comprise entre 2000 et 2100.")

    async with httpx.AsyncClient(
        base_url=settings.MCP_SERVER_URL,
        headers={"X-API-Key": settings.MCP_API_KEY},
        timeout=settings.HTTP_TIMEOUT,
    ) as client:
        response = await client.get(
            "/tools/declarations-fiscales/tva",
            params={"mois": mois, "annee": annee},
        )
        response.raise_for_status()
        return json.dumps(response.json(), ensure_ascii=False)


@tool
async def analyser_facture_devise(
    facture_id: int,
    taux_actuel_tnd_pour_devise: float | None = None,
    source_taux_saisie: str | None = None,
) -> str:
    """Analyse une facture OCR en devise sans prévoir ni exécuter un paiement.

    Si un taux est explicitement fourni, le code calcule des scénarios ±2 % /
    ±5 %. Il ne le présente pas comme un taux BCT ou bancaire final.
    """
    if facture_id <= 0:
        raise ValueError("L'identifiant de facture doit être positif.")
    if (
        taux_actuel_tnd_pour_devise is not None
        and taux_actuel_tnd_pour_devise <= 0
    ):
        raise ValueError("Le taux doit être strictement positif.")

    params = {}
    if taux_actuel_tnd_pour_devise is not None:
        params["taux_actuel_tnd_pour_devise"] = (
            taux_actuel_tnd_pour_devise
        )
    if source_taux_saisie:
        params["source_taux_saisie"] = source_taux_saisie

    async with httpx.AsyncClient(
        base_url=settings.MCP_SERVER_URL,
        headers={"X-API-Key": settings.MCP_API_KEY},
        timeout=settings.HTTP_TIMEOUT,
    ) as client:
        response = await client.get(
            f"/tools/factures-devises/{facture_id}/analyser",
            params=params,
        )
        response.raise_for_status()
        return json.dumps(response.json(), ensure_ascii=False)


@tool
async def analyser_ecarts_budget(demande_json: str) -> str:
    """Compare budgets et dépenses normalisés par département et catégorie.

    Le JSON doit décrire mois, année, budgets, dépenses et catégories. Tous les
    écarts sont calculés par Python; aucun endpoint de budget DWEXO n'est
    supposé disponible tant que sa source n'est pas vérifiée.
    """
    from mcp_server.schemas.budget_variance_schemas import DemandeAnalyseBudget

    demande = DemandeAnalyseBudget.model_validate_json(demande_json)

    async with httpx.AsyncClient(
        base_url=settings.MCP_SERVER_URL,
        headers={"X-API-Key": settings.MCP_API_KEY},
        timeout=settings.HTTP_TIMEOUT,
    ) as client:
        response = await client.post(
            "/tools/budgets/comparer",
            json=demande.model_dump(mode="json"),
        )
        response.raise_for_status()
        return json.dumps(response.json(), ensure_ascii=False)


@tool
async def controler_facture_avant_paiement(demande_json: str) -> str:
    """Contrôle une facture OCR avant toute préparation de paiement.

    Le JSON peut fournir le taux TVA validé, le timbre fiscal, les lignes de
    commande, les lignes livrées et les lignes facturées. Aucun paiement ou
    ordre de paiement n'est créé.
    """
    from mcp_server.schemas.prepayment_invoice_schemas import (
        DemandeControleAvantPaiement,
    )

    demande = DemandeControleAvantPaiement.model_validate_json(demande_json)

    async with httpx.AsyncClient(
        base_url=settings.MCP_SERVER_URL,
        headers={"X-API-Key": settings.MCP_API_KEY},
        timeout=settings.HTTP_TIMEOUT,
    ) as client:
        response = await client.post(
            "/tools/factures/controle-prepaiement",
            json=demande.model_dump(mode="json"),
        )
        response.raise_for_status()
        return json.dumps(response.json(), ensure_ascii=False)


@tool
async def consulter_echeances_financieres(
    mois: int | None = None,
    annee: int | None = None,
) -> str:
    """Consulte le statut des sources de chèques, effets et soldes.

    Sans période explicite, le rapport porte sur le mois en cours. Les sources
    actuellement non confirmées sont retournées comme not_available; aucun
    montant ni aucune prévision de trésorerie ne sont inventés.
    """
    aujourdhui = date.today()
    mois_rapport = aujourdhui.month if mois is None else mois
    annee_rapport = aujourdhui.year if annee is None else annee
    if not 1 <= mois_rapport <= 12:
        raise ValueError("Le mois doit être compris entre 1 et 12.")
    if not 2000 <= annee_rapport <= 2100:
        raise ValueError("L'année doit être comprise entre 2000 et 2100.")

    async with httpx.AsyncClient(
        base_url=settings.MCP_SERVER_URL,
        headers={"X-API-Key": settings.MCP_API_KEY},
        timeout=settings.HTTP_TIMEOUT,
    ) as client:
        response = await client.get(
            "/tools/echeances/rapport",
            params={"mois": mois_rapport, "annee": annee_rapport},
        )
        response.raise_for_status()
        return json.dumps(response.json(), ensure_ascii=False)


@tool
async def classer_factures(demande_json: str) -> str:
    """Classe les factures enregistrées avec un JSON DemandeClassification.

    Chaque facture doit contenir facture_id, fournisseur et tresorerie.
    La trésorerie doit fournir devise, solde_disponible,
    encaissements_prevus et decaissements_prevus. Les sections historique,
    conditions et obligations peuvent être ajoutées si elles sont connues.
    Ne fabrique aucune donnée manquante.
    """
    demande = DemandeClassification.model_validate_json(demande_json)
    demande = demande.model_copy(update={"avec_explication_ia": False})

    async with AsyncSessionLocal() as db:
        resultat = await priorite_factures_service.analyser_factures(
            demande=demande,
            db=db,
        )

    return resultat.model_dump_json()
