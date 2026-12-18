from typing import Annotated

from fastapi import APIRouter, Query, Security

from mcp_server.schemas.maturity_schemas import (
    ParametresRapportEcheances,
    RapportEcheances,
)
from mcp_server.security import verify_api_key
from mcp_server.services.maturity_service import maturity_service


router = APIRouter(
    prefix="/tools/echeances",
    tags=["Suivi des échéances"],
    dependencies=[Security(verify_api_key)],
)


@router.get("/rapport", response_model=RapportEcheances)
async def obtenir_rapport_echeances(
    parametres: Annotated[ParametresRapportEcheances, Query()],
) -> RapportEcheances:
    return await maturity_service.preparer_rapport(
        mois=parametres.mois,
        annee=parametres.annee,
    )
