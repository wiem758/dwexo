from fastapi import APIRouter, HTTPException, Security, status

from mcp_server.schemas.prepayment_invoice_schemas import (
    DemandeControleAvantPaiement,
    RapportControleAvantPaiement,
)
from mcp_server.security import verify_api_key
from mcp_server.services.database import AsyncSessionLocal
from mcp_server.services.prepayment_invoice_service import (
    prepayment_invoice_service,
)


router = APIRouter(
    prefix="/tools/factures",
    tags=["Contrôle avant paiement"],
    dependencies=[Security(verify_api_key)],
)


@router.post(
    "/controle-prepaiement",
    response_model=RapportControleAvantPaiement,
)
async def controler_facture_avant_paiement(
    demande: DemandeControleAvantPaiement,
) -> RapportControleAvantPaiement:
    async with AsyncSessionLocal() as db:
        try:
            return await prepayment_invoice_service.controler(
                db=db,
                demande=demande,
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
