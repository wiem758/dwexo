from fastapi import APIRouter, Security

from mcp_server.schemas.budget_variance_schemas import (
    DemandeAnalyseBudget,
    RapportEcartsBudget,
)
from mcp_server.security import verify_api_key
from mcp_server.services.budget_variance_service import (
    budget_variance_service,
)


router = APIRouter(
    prefix="/tools/budgets",
    tags=["Écarts budget vs réel"],
    dependencies=[Security(verify_api_key)],
)


@router.post("/comparer", response_model=RapportEcartsBudget)
async def comparer_budget_reel(
    demande: DemandeAnalyseBudget,
) -> RapportEcartsBudget:
    return budget_variance_service.analyser(demande)
