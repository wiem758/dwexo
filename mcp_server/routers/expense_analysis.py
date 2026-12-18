from typing import Annotated

from fastapi import APIRouter, Depends, Query, Security
from sqlalchemy.ext.asyncio import AsyncSession

from mcp_server.schemas.expense_analysis_schemas import (
    ParametresEvolutionDepenses,
    ReponseEvolutionDepenses,
)
from mcp_server.security import verify_api_key
from mcp_server.services.database import get_db
from mcp_server.services.expense_analysis_service import (
    expense_analysis_service,
)


router = APIRouter(
    prefix="/tools/depenses",
    tags=["Analyse des dépenses"],
    dependencies=[Security(verify_api_key)],
)


@router.get(
    "/evolution",
    response_model=ReponseEvolutionDepenses,
)
async def obtenir_evolution_depenses(
    parametres: Annotated[ParametresEvolutionDepenses, Query()],
    db: AsyncSession = Depends(get_db),
) -> ReponseEvolutionDepenses:
    return await expense_analysis_service.analyser(
        db=db,
        jours=parametres.jours,
    )
