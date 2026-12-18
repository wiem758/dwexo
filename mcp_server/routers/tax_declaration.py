from typing import Annotated

from fastapi import APIRouter, Depends, Query, Security
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from mcp_server.schemas.tax_declaration_schemas import (
    DemandePreparationTVA,
    ReponsePreparationTVA,
)
from mcp_server.security import verify_api_key
from mcp_server.services.database import get_db
from mcp_server.services.tax_declaration_service import (
    tax_declaration_service,
)


router = APIRouter(
    prefix="/tools/declarations-fiscales",
    tags=["Préparation fiscale"],
    dependencies=[Security(verify_api_key)],
)


@router.get("/tva", response_model=ReponsePreparationTVA)
async def preparer_tva(
    parametres: Annotated[DemandePreparationTVA, Query()],
    db: AsyncSession = Depends(get_db),
) -> ReponsePreparationTVA:
    return await tax_declaration_service.preparer(
        db=db,
        mois=parametres.mois,
        annee=parametres.annee,
    )


@router.get("/tva/export.csv")
async def exporter_preparation_tva(
    parametres: Annotated[DemandePreparationTVA, Query()],
    db: AsyncSession = Depends(get_db),
) -> Response:
    rapport = await tax_declaration_service.preparer(
        db=db,
        mois=parametres.mois,
        annee=parametres.annee,
    )
    contenu = tax_declaration_service.exporter_csv(rapport)
    nom_fichier = (
        f"preparation_tva_{parametres.annee}_{parametres.mois:02d}.csv"
    )
    return Response(
        content=contenu,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{nom_fichier}"'
        },
    )
