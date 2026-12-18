from datetime import date

from pydantic import BaseModel, Field


class ParametresEvolutionDepenses(BaseModel):
    jours: int = Field(default=30, ge=7, le=365)


class PeriodeDepenses(BaseModel):
    debut: date
    fin: date


class EvolutionFournisseurDepenses(BaseModel):
    fournisseur: str
    montant_actuel: float
    montant_precedent: float
    montant_moyen_par_facture_actuel: float | None
    montant_moyen_par_facture_precedent: float | None
    variation: float
    variation_pct: float | None
    factures_actuelles: int
    factures_precedentes: int


class EvolutionDeviseDepenses(BaseModel):
    devise: str
    montant_actuel: float
    montant_precedent: float
    montant_moyen_par_facture_actuel: float | None
    montant_moyen_par_facture_precedent: float | None
    variation: float
    variation_pct: float | None
    factures_actuelles: int
    factures_precedentes: int
    hausse: bool
    fournisseurs_en_hausse: list[EvolutionFournisseurDepenses]


class ReponseEvolutionDepenses(BaseModel):
    periode_actuelle: PeriodeDepenses
    periode_precedente: PeriodeDepenses
    evolutions_par_devise: list[EvolutionDeviseDepenses]
    avertissements: list[str]
