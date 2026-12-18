from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class StatutSource(str, Enum):
    DISPONIBLE = "available"
    NON_DISPONIBLE = "not_available"


class StatutFactureDevise(str, Enum):
    ANALYSABLE = "analysable"
    A_VERIFIER = "a_verifier"
    REFUSEE = "refusee"


class ParametresAnalyseDevise(BaseModel):
    taux_actuel_tnd_pour_devise: Decimal | None = Field(default=None, gt=0)
    source_taux_saisie: str | None = Field(default=None, max_length=255)

    @field_validator("source_taux_saisie")
    @classmethod
    def nettoyer_source(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class SourceAnalyseDevise(BaseModel):
    statut: StatutSource
    explication: str
    source: str | None = None
    date_observation: date | None = None


class ScenarioChange(BaseModel):
    nom: str
    variation_pct: Decimal
    taux_tnd_pour_devise: Decimal
    montant_tnd: Decimal
    ecart_tnd_vs_base: Decimal


class FactureDeviseAnalyse(BaseModel):
    facture_id: int
    numero_facture: str
    fournisseur: str
    date_facture: date | None
    date_echeance: date | None
    montant_devise: Decimal
    devise: str
    remise_anticipee_devise: Decimal | None
    confiance_ocr: float | None
    champs_a_verifier: list[str]
    statut: StatutFactureDevise
    anomalies: list[str]


class RapportFactureDevise(BaseModel):
    facture: FactureDeviseAnalyse
    taux_bct_du_jour: SourceAnalyseDevise
    historique_taux_bct: SourceAnalyseDevise
    contexte_marche_web: SourceAnalyseDevise
    ecarts_change_passes: SourceAnalyseDevise
    tresorerie: SourceAnalyseDevise
    previsions_tresorerie: SourceAnalyseDevise
    iban_fournisseur: SourceAnalyseDevise
    taux_utilise_simulation: Decimal | None
    source_taux_simulation: str | None
    scenarii: list[ScenarioChange]
    montant_escompte_devise: Decimal | None
    montant_escompte_tnd: Decimal | None
    cout_actuel_tnd: Decimal | None
    avertissements: list[str]
