from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, model_validator


class StatutFiscal(str, Enum):
    CALCULE = "calcule"
    PARTIEL = "partiel"
    A_VERIFIER = "a_verifier"
    NON_DISPONIBLE = "non_disponible"
    NON_CALCULABLE = "non_calculable"


class DemandePreparationTVA(BaseModel):
    mois: int = Field(ge=1, le=12)
    annee: int = Field(ge=2000, le=2100)


class IndicateurFiscal(BaseModel):
    statut: StatutFiscal
    montant: Decimal | None = Field(default=None, ge=0)
    devise: str | None = Field(default=None, min_length=3, max_length=3)
    explication: str


class FactureAchatFiscal(BaseModel):
    facture_id: int
    numero_facture: str
    fournisseur: str
    date_facture: date | None
    date_utilisee_pour_periode: date | None
    date_facture_absente: bool
    devise: str | None
    montant_ht: Decimal | None = Field(default=None, ge=0)
    montant_tva_facture: Decimal | None = Field(default=None, ge=0)
    montant_ttc: Decimal | None = Field(default=None, ge=0)
    taux_tva_observe_pct: Decimal | None = None
    champs_ocr_a_verifier: list[str] = Field(default_factory=list)
    anomalies: list[str] = Field(default_factory=list)
    statut: StatutFiscal


class FactureNonAnalysable(BaseModel):
    facture_id: int
    numero_facture: str | None = None
    fournisseur: str | None = None
    erreurs: list[str]


class TotauxAchatParDevise(BaseModel):
    devise: str
    nombre_factures: int
    nombre_ht_renseigne: int
    nombre_tva_renseignee: int
    nombre_ttc_renseigne: int
    total_ht: Decimal | None = None
    total_tva_facturee: Decimal | None = None
    total_ttc: Decimal | None = None
    tva_facturee_complete: bool


class ReponsePreparationTVA(BaseModel):
    mois: int
    annee: int
    debut_periode: date
    fin_periode: date
    nombre_factures_achats: int
    nombre_factures_non_analysables: int
    totaux_achats_par_devise: list[TotauxAchatParDevise]
    tva_collectee: IndicateurFiscal
    tva_facturee_sur_achats: list[IndicateurFiscal]
    tva_deductible: IndicateurFiscal
    tva_a_payer: IndicateurFiscal
    retenue_a_la_source: IndicateurFiscal
    factures: list[FactureAchatFiscal]
    factures_non_analysables: list[FactureNonAnalysable]
    nombre_factures_a_verifier: int
    statut_preparation: StatutFiscal
    avertissements: list[str]
