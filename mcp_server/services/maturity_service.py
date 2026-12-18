from calendar import monthrange
from datetime import date

from mcp_server.schemas.maturity_schemas import (
    DisponibiliteSource,
    RapportEcheances,
)
from mcp_server.services.maturity_sources import (
    ChequesEffetsAEncaisserAdapter,
    ChequesEffetsAPayerAdapter,
    SoldesBancairesAdapter,
    SoldesCaissesAdapter,
)


class MaturityService:
    def __init__(
        self,
        echeances_a_payer=None,
        echeances_a_encaisser=None,
        soldes_bancaires=None,
        soldes_caisses=None,
    ):
        self.echeances_a_payer = (
            echeances_a_payer or ChequesEffetsAPayerAdapter()
        )
        self.echeances_a_encaisser = (
            echeances_a_encaisser or ChequesEffetsAEncaisserAdapter()
        )
        self.soldes_bancaires = soldes_bancaires or SoldesBancairesAdapter()
        self.soldes_caisses = soldes_caisses or SoldesCaissesAdapter()

    async def preparer_rapport(
        self,
        mois: int,
        annee: int,
    ) -> RapportEcheances:
        if not 1 <= mois <= 12:
            raise ValueError("Le mois doit être compris entre 1 et 12.")
        if not 2000 <= annee <= 2100:
            raise ValueError("L'année doit être comprise entre 2000 et 2100.")

        debut = date(annee, mois, 1)
        fin = date(annee, mois, monthrange(annee, mois)[1])

        echeances_a_payer = await self.echeances_a_payer.recuperer(debut, fin)
        echeances_a_encaisser = await self.echeances_a_encaisser.recuperer(
            debut,
            fin,
        )
        soldes_bancaires = await self.soldes_bancaires.recuperer()
        soldes_caisses = await self.soldes_caisses.recuperer()

        return RapportEcheances(
            mois=mois,
            annee=annee,
            debut_periode=debut,
            fin_periode=fin,
            echeances_a_payer=echeances_a_payer,
            echeances_a_encaisser=echeances_a_encaisser,
            soldes_bancaires=soldes_bancaires,
            soldes_caisses=soldes_caisses,
            statut_prevision_tresorerie=DisponibiliteSource.NOT_AVAILABLE,
            prevision_tresorerie=None,
            avertissements=[
                "Les sources des chèques et effets et des soldes de caisses "
                "ne sont pas disponibles ou confirmées.",
                "Le contrat JSON de l'endpoint des comptes bancaires n'est pas "
                "vérifié; aucun montant retourné n'est interprété.",
                "Aucun calendrier financier ni calcul prévisionnel n'est "
                "produit sans échéances et soldes réels validés.",
                "Ce service est en lecture seule : aucun paiement ni "
                "encaissement n'est exécuté.",
            ],
        )


maturity_service = MaturityService()
