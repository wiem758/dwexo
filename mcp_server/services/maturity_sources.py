from datetime import date

from mcp_server.schemas.maturity_schemas import (
    DisponibiliteSource,
    ReponseSourceEcheances,
    ReponseSourceSoldes,
    SourceEcheances,
    SourceSoldes,
)


class ChequesEffetsAPayerAdapter:
    async def recuperer(
        self,
        date_debut: date,
        date_fin: date,
    ) -> ReponseSourceEcheances:
        return ReponseSourceEcheances(
            source=SourceEcheances.A_PAYER,
            disponibilite=DisponibiliteSource.NOT_AVAILABLE,
            date_debut=date_debut,
            date_fin=date_fin,
            explication=(
                "Aucun endpoint DWEXO confirmé pour les chèques et effets "
                "à payer."
            ),
        )


class ChequesEffetsAEncaisserAdapter:
    async def recuperer(
        self,
        date_debut: date,
        date_fin: date,
    ) -> ReponseSourceEcheances:
        return ReponseSourceEcheances(
            source=SourceEcheances.A_ENCAISSER,
            disponibilite=DisponibiliteSource.NOT_AVAILABLE,
            date_debut=date_debut,
            date_fin=date_fin,
            explication=(
                "Aucun endpoint DWEXO confirmé pour les chèques et effets "
                "à encaisser."
            ),
        )


class SoldesBancairesAdapter:
    endpoint = "/bank-account/all"
    parametres_endpoint = {"trend": False, "months": 0}

    async def recuperer(self) -> ReponseSourceSoldes:
        return ReponseSourceSoldes(
            source=SourceSoldes.BANCAIRES,
            disponibilite=DisponibiliteSource.NOT_AVAILABLE,
            endpoint=self.endpoint,
            parametres_endpoint=self.parametres_endpoint,
            explication=(
                "L'endpoint bancaire est identifié, mais son contrat de "
                "réponse n'a pas été vérifié. Aucun solde n'est interprété."
            ),
        )


class SoldesCaissesAdapter:
    async def recuperer(self) -> ReponseSourceSoldes:
        return ReponseSourceSoldes(
            source=SourceSoldes.CAISSES,
            disponibilite=DisponibiliteSource.NOT_AVAILABLE,
            explication=(
                "Aucun endpoint actif et confirmé pour les soldes des caisses."
            ),
        )
