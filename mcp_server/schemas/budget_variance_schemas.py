from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class StatutSourceBudget(str, Enum):
    DISPONIBLE = "available"
    NON_DISPONIBLE = "not_available"


class LigneBudgetDepartement(BaseModel):
    departement: str = Field(min_length=1, max_length=255)
    budget_prevu: Decimal = Field(ge=0)
    devise: str = Field(default="TND", min_length=3, max_length=3)

    @field_validator("departement")
    @classmethod
    def nettoyer_departement(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Le département est obligatoire.")
        return value

    @field_validator("devise")
    @classmethod
    def normaliser_devise(cls, value: str) -> str:
        return value.upper()


class LigneDepenseDepartement(BaseModel):
    departement: str = Field(min_length=1, max_length=255)
    depense_reelle: Decimal = Field(ge=0)
    devise: str = Field(default="TND", min_length=3, max_length=3)

    @field_validator("departement")
    @classmethod
    def nettoyer_departement(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Le département est obligatoire.")
        return value

    @field_validator("devise")
    @classmethod
    def normaliser_devise(cls, value: str) -> str:
        return value.upper()


class LigneBudgetCategorie(BaseModel):
    departement: str = Field(min_length=1, max_length=255)
    categorie: str = Field(min_length=1, max_length=255)
    budget_prevu: Decimal = Field(ge=0)
    depense_reelle: Decimal = Field(ge=0)
    devise: str = Field(default="TND", min_length=3, max_length=3)

    @field_validator("devise")
    @classmethod
    def normaliser_devise(cls, value: str) -> str:
        return value.upper()


class DemandeAnalyseBudget(BaseModel):
    mois: int = Field(ge=1, le=12)
    annee: int = Field(ge=2000, le=2100)
    budgets: list[LigneBudgetDepartement] = Field(default_factory=list)
    depenses: list[LigneDepenseDepartement] = Field(default_factory=list)
    categories: list[LigneBudgetCategorie] = Field(default_factory=list)


class SourceBudget(BaseModel):
    statut: StatutSourceBudget
    explication: str


class EcartCategorie(BaseModel):
    departement: str
    categorie: str
    devise: str
    budget_prevu: Decimal
    depense_reelle: Decimal
    ecart: Decimal
    ecart_pct: Decimal | None


class EcartDepartement(BaseModel):
    departement: str
    devise: str
    budget_prevu: Decimal
    depense_reelle: Decimal
    ecart: Decimal
    ecart_pct: Decimal | None
    statut: str


class RapportEcartsBudget(BaseModel):
    mois: int
    annee: int
    debut_periode: date
    fin_periode: date
    source_budgets: SourceBudget
    source_depenses: SourceBudget
    nombre_departements_analyses: int
    nombre_departements_en_depassement: int
    ecarts_departements: list[EcartDepartement]
    ecarts_categories: list[EcartCategorie]
    avertissements: list[str]
