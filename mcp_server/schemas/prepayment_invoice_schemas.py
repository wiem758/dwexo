from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field


class StatutControleFacture(str, Enum):
    CONFORME = "conforme"
    ANOMALIE = "anomalie"
    A_VERIFIER = "a_verifier"
    INDISPONIBLE = "indisponible"


class StatutPrepaiement(str, Enum):
    AUTORISE_AUTOMATIQUEMENT = "autorise_automatiquement"
    A_VALIDER = "a_valider"
    BLOQUE = "bloque"


class LigneCommande(BaseModel):
    reference_produit: str | None = None
    designation: str = Field(min_length=1, max_length=255)
    quantite: Decimal = Field(gt=0)
    prix_unitaire_ht: Decimal = Field(ge=0)


class LigneLivraison(BaseModel):
    reference_produit: str | None = None
    designation: str = Field(min_length=1, max_length=255)
    quantite_livree: Decimal = Field(ge=0)


class LigneFactureAComparer(BaseModel):
    reference_produit: str | None = None
    designation: str = Field(min_length=1, max_length=255)
    quantite: Decimal = Field(gt=0)
    prix_unitaire_ht: Decimal = Field(ge=0)


class ConfigurationTVATimbre(BaseModel):
    taux_tva_pct: Decimal | None = Field(default=None, ge=0)
    timbre_fiscal: Decimal | None = Field(default=None, ge=0)


class DemandeControleAvantPaiement(BaseModel):
    facture_id: int = Field(gt=0)
    taux_tva_pct: Decimal | None = Field(default=None, ge=0)
    timbre_fiscal: Decimal | None = Field(default=None, ge=0)
    lignes_commande: list[LigneCommande] = Field(default_factory=list)
    lignes_livraison: list[LigneLivraison] = Field(default_factory=list)
    lignes_facture: list[LigneFactureAComparer] = Field(default_factory=list)


class ControleMontants(BaseModel):
    statut: StatutControleFacture
    montant_ht: Decimal | None
    montant_tva: Decimal | None
    timbre_fiscal: Decimal | None
    montant_ttc: Decimal | None
    tva_calculee: Decimal | None
    ttc_calcule: Decimal | None
    ecart_tva: Decimal | None
    ecart_ttc: Decimal | None
    explication: str


class ControleDoublon(BaseModel):
    statut: StatutControleFacture
    doublon_exact: bool
    nombres_similaires: int
    explication: str


class ControleCommande(BaseModel):
    statut: StatutControleFacture
    correspondances: list[str] = Field(default_factory=list)
    anomalies: list[str] = Field(default_factory=list)
    explication: str


class ControleLivraison(BaseModel):
    statut: StatutControleFacture
    correspondances: list[str] = Field(default_factory=list)
    anomalies: list[str] = Field(default_factory=list)
    explication: str


class ProjetOrdrePaiement(BaseModel):
    fournisseur: str
    numero_facture: str
    montant_ttc: Decimal
    devise: str
    date_echeance: date | None
    statut: str = "non_prepare"


class RapportControleAvantPaiement(BaseModel):
    facture_id: int
    fournisseur: str
    numero_facture: str
    devise: str
    date_echeance: date | None
    montant_ttc: Decimal
    controle_montants: ControleMontants
    controle_doublon: ControleDoublon
    controle_commande: ControleCommande
    controle_livraison: ControleLivraison
    statut_paiement_preparation: StatutPrepaiement
    projet_ordre_paiement: ProjetOrdrePaiement | None
    blocage_effectif: bool
    paiement_execute: bool = False
    recommandations: list[str]
    avertissements: list[str]
