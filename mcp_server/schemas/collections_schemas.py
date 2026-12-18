from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


Money = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=3)]


class TrancheAnciennete(str, Enum):
    NON_ECHU = "non_echu"
    JOURS_0_30 = "0_30_jours"
    JOURS_31_60 = "31_60_jours"
    JOURS_61_90 = "61_90_jours"
    PLUS_90 = "plus_90_jours"
    A_COMPLETER = "a_completer"


class NiveauRelance(str, Enum):
    PREVENTIF = "preventif"
    AMICAL = "amical"
    FERME = "ferme"
    ECHEANCIER = "echeancier"
    MISE_EN_DEMEURE_A_VALIDER = "mise_en_demeure_a_valider"
    CONTENTIEUX_A_VALIDER = "contentieux_a_valider"
    AUCUNE_RELANCE = "aucune_relance"
    VERIFIER_RAPPROCHEMENT = "verifier_rapprochement"
    COMPLETER_DONNEES = "completer_donnees"
    RESOUDRE_LITIGE = "resoudre_litige"


class InstrumentImpayé(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    instrument_id: str = Field(min_length=1, max_length=100)
    type: str = Field(min_length=1, max_length=50)
    date_retour: date | None = None
    montant: Money
    devise: str = Field(min_length=3, max_length=3)
    motif: str | None = Field(default=None, max_length=500)
    document_reference: str | None = Field(default=None, max_length=500)


class FactureClientRecouvrement(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    facture_id: str = Field(min_length=1, max_length=100)
    client_id: str = Field(min_length=1, max_length=100)
    numero_facture: str = Field(min_length=1, max_length=100)
    date_facture: date | None = None
    date_echeance: date | None = None
    devise: str = Field(min_length=3, max_length=3)
    montant_ttc: Money
    montant_paye_rapproche: Money = Decimal("0")
    avoirs_imputes: Money = Decimal("0")
    avoirs_non_imputes: Money = Decimal("0")
    reste_a_payer_source: Money | None = None
    paiement_probable_non_rapproche: bool = False
    litige_ouvert: bool = False
    notes_litige: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def verifier_montants(self):
        if self.montant_paye_rapproche + self.avoirs_imputes > self.montant_ttc:
            raise ValueError(
                "Paiements rapprochés et avoirs imputés dépassent le TTC."
            )
        return self

    @property
    def reste_a_payer_calcule(self) -> Decimal:
        return (
            self.montant_ttc
            - self.montant_paye_rapproche
            - self.avoirs_imputes
        )


class HistoriquePaiementsClient(BaseModel):
    nombre_paiements_12_mois: int | None = Field(default=None, ge=0)
    retard_moyen_jours: float | None = Field(default=None, ge=0)
    nombre_retards_12_mois: int | None = Field(default=None, ge=0)
    cheques_impayes_12_mois: int | None = Field(default=None, ge=0)
    promesses_non_tenues_12_mois: int | None = Field(default=None, ge=0)
    part_paiements_partiels: float | None = Field(default=None, ge=0, le=1)
    anciennete_relation_annees: float | None = Field(default=None, ge=0)


class ClientRecouvrement(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    client_id: str = Field(min_length=1, max_length=100)
    nom: str = Field(min_length=1, max_length=255)
    historique: HistoriquePaiementsClient = Field(
        default_factory=HistoriquePaiementsClient
    )
    date_derniere_relance: date | None = None
    historique_relances_disponible: bool = False
    canal_prefere: str | None = Field(default=None, max_length=40)
    langue_preferee: str | None = Field(default=None, max_length=20)
    contact_nom: str | None = Field(default=None, max_length=255)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_telephone: str | None = Field(default=None, max_length=50)
    est_aussi_fournisseur: bool = False
    note_libre: str | None = Field(default=None, max_length=4000)
    instruments_impayes: list[InstrumentImpayé] = Field(default_factory=list)


class IndicateursDSO(BaseModel):
    duree_periode_jours: int = Field(default=30, ge=1, le=366)
    solde_clients_actuel_tnd: Money | None = None
    chiffre_affaires_credit_actuel_tnd: Money | None = None
    solde_clients_precedent_tnd: Money | None = None
    chiffre_affaires_credit_precedent_tnd: Money | None = None


class PonderationRecouvrement(BaseModel):
    retard: float = Field(default=35, ge=0, le=100)
    montant: float = Field(default=30, ge=0, le=100)
    risque_client: float = Field(default=25, ge=0, le=100)
    temps_depuis_relance: float = Field(default=10, ge=0, le=100)
    montant_reference_tnd: Money = Decimal("50000")
    jours_retard_reference: int = Field(default=90, ge=1, le=3650)
    jours_relance_reference: int = Field(default=30, ge=1, le=3650)

    @model_validator(mode="after")
    def ponderations_non_nulles(self):
        if self.retard + self.montant + self.risque_client + self.temps_depuis_relance <= 0:
            raise ValueError("Au moins une pondération doit être positive.")
        return self


class DemandeAnalyseRecouvrement(BaseModel):
    date_analyse: date = Field(default_factory=date.today)
    factures: list[FactureClientRecouvrement] = Field(max_length=10000)
    clients: list[ClientRecouvrement] = Field(max_length=5000)
    indicateurs_dso: IndicateursDSO = Field(default_factory=IndicateursDSO)
    ponderations: PonderationRecouvrement = Field(
        default_factory=PonderationRecouvrement
    )

    @model_validator(mode="after")
    def verifier_references_et_unicite(self):
        ids_factures = [facture.facture_id for facture in self.factures]
        if len(ids_factures) != len(set(ids_factures)):
            raise ValueError("Les identifiants de facture doivent être uniques.")

        ids_clients = [client.client_id for client in self.clients]
        if len(ids_clients) != len(set(ids_clients)):
            raise ValueError("Les identifiants clients doivent être uniques.")

        clients_inconnus = sorted(
            {facture.client_id for facture in self.factures} - set(ids_clients)
        )
        if clients_inconnus:
            raise ValueError(
                "Profil client manquant pour : " + ", ".join(clients_inconnus)
            )
        return self


class TrancheBalanceAgee(BaseModel):
    tranche: TrancheAnciennete
    nombre_factures: int = Field(ge=0)
    montant: Money


class IndicateurDSOResultat(BaseModel):
    dso_actuel_jours: float | None = None
    dso_precedent_jours: float | None = None
    variation_jours: float | None = None
    avertissement: str | None = None
    constats: list[str] = Field(default_factory=list)


class FactureAAnalyser(BaseModel):
    facture_id: str
    numero_facture: str
    date_echeance: date | None
    devise: str
    reste_a_payer: Money
    avoirs_non_imputes: Money
    jours_retard: int | None
    tranche: TrancheAnciennete
    relance_suspendue: bool
    motif_suspension: str | None = None
    anomalie_reste_source: bool = False


class ClientClassementRecouvrement(BaseModel):
    rang: int | None = None
    client_id: str
    client: str
    devise: str
    montant_total_du: Money
    montant_eligible_relance: Money
    balance_agee: list[TrancheBalanceAgee]
    score_priorite: float | None
    sous_scores: dict[str, float | None]
    niveau_relance: NiveauRelance
    raisons: list[str]
    avertissements: list[str]
    factures: list[FactureAAnalyser]
    canal_prefere: str | None = None
    langue_preferee: str | None = None
    contact_nom: str | None = None
    contact_email: str | None = None
    contact_telephone: str | None = None
    est_aussi_fournisseur: bool = False
    instruments_impayes: list[InstrumentImpayé]


class ReponseAnalyseRecouvrement(BaseModel):
    date_analyse: date
    balance_agee_par_devise: dict[str, list[TrancheBalanceAgee]]
    total_en_retard_par_devise: dict[str, Money]
    nombre_factures_a_completer: int
    clients_classes: list[ClientClassementRecouvrement]
    dso: IndicateurDSOResultat
    avertissements: list[str]
