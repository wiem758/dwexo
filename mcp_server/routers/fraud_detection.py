from fastapi import APIRouter, Depends, HTTPException, Security, status
from sqlalchemy.ext.asyncio import AsyncSession

from mcp_server.schemas.fraud_detection_schemas import (
    ReponseAnalyseRisqueFacture,
)
from mcp_server.security import verify_api_key
from mcp_server.services.database import get_db
from mcp_server.services.fraud_detection_service import (
    fraud_detection_service,
)


router = APIRouter(
    prefix="/tools/risque-factures",
    tags=["Détection d'anomalies fournisseurs"],
    dependencies=[Security(verify_api_key)],
)


@router.get(
    "/{facture_id}/analyser",
    response_model=ReponseAnalyseRisqueFacture,
)
async def analyser_risque_facture(
    facture_id: int,
    db: AsyncSession = Depends(get_db),
) -> ReponseAnalyseRisqueFacture:
    if facture_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="L'identifiant de facture doit être positif.",
        )
    try:
        return await fraud_detection_service.analyser_facture(
            db=db,
            facture_id=facture_id,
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
