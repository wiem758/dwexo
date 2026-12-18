from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class DisponibiliteSource(str, Enum):
    AVAILABLE = "available"
    NOT_AVAILABLE = "not_available"


class TypeInstrument(str, Enum):
    CHEQUE = "cheque"
    EFFET = "effet"


class SourceEcheances(str, Enum):
    A_PAYER = "cheques_effets_a_payer"
    A_ENCAISSER = "cheques_effets_a_encaisser"


class SourceSoldes(str, Enum):
    BANCAIRES = "soldes_bancaires"
    CAISSES = "soldes_caisses"


class ParametresRapportEcheances(BaseModel):
    mois: int = Field(ge=1, le=12)
    annee: int = Field(ge=2000, le=2100)


class EcheanceFinanciere(BaseModel):
    reference: str = Field(min_length=1, max_length=100)
    instrument: TypeInstrument
    tiers: str = Field(min_length=1, max_length=255)
    date_echeance: date
    montant: Decimal = Field(gt=0)
    devise: str = Field(min_length=3, max_length=3)

    @field_validator("devise")
    @classmethod
    def normaliser_devise(cls, value: str) -> str:
        return value.upper()


class SoldeTresorerie(BaseModel):
    compte_id: str = Field(min_length=1, max_length=100)
    libelle: str = Field(min_length=1, max_length=255)
    montant: Decimal
    devise: str = Field(min_length=3, max_length=3)
    date_solde: date

    @field_validator("devise")
    @classmethod
    def normaliser_devise(cls, value: str) -> str:
        return value.upper()


class ReponseSourceEcheances(BaseModel):
    source: SourceEcheances
    disponibilite: DisponibiliteSource
    date_debut: date
    date_fin: date
    endpoint: str | None = None
    echeances: list[EcheanceFinanciere] = Field(default_factory=list)
    explication: str


class ReponseSourceSoldes(BaseModel):
    source: SourceSoldes
    disponibilite: DisponibiliteSource
    endpoint: str | None = None
    parametres_endpoint: dict[str, str | int | bool] | None = None
    soldes: list[SoldeTresorerie] = Field(default_factory=list)
    explication: str


class RapportEcheances(BaseModel):
    mois: int
    annee: int
    debut_periode: date
    fin_periode: date
    echeances_a_payer: ReponseSourceEcheances
    echeances_a_encaisser: ReponseSourceEcheances
    soldes_bancaires: ReponseSourceSoldes
    soldes_caisses: ReponseSourceSoldes
    statut_prevision_tresorerie: DisponibiliteSource
    prevision_tresorerie: None = None
    avertissements: list[str]
