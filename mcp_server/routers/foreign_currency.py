from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Security, status

from mcp_server.schemas.foreign_currency_schemas import (
    ParametresAnalyseDevise,
    RapportFactureDevise,
)
from mcp_server.security import verify_api_key
from mcp_server.services.database import AsyncSessionLocal
from mcp_server.services.foreign_currency_service import (
    foreign_currency_service,
)


router = APIRouter(
    prefix="/tools/factures-devises",
    tags=["Factures en devises"],
    dependencies=[Security(verify_api_key)],
)


@router.get(
    "/{facture_id}/analyser",
    response_model=RapportFactureDevise,
)
async def analyser_facture_devise(
    facture_id: int,
    parametres: Annotated[ParametresAnalyseDevise, Query()],
) -> RapportFactureDevise:
    async with AsyncSessionLocal() as db:
        try:
            return await foreign_currency_service.analyser(
                db=db,
                facture_id=facture_id,
                taux_actuel_tnd_pour_devise=(
                    parametres.taux_actuel_tnd_pour_devise
                ),
                source_taux_saisie=parametres.source_taux_saisie,
            )
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
