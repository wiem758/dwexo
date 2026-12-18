from enum import Enum

from pydantic import BaseModel, Field, model_validator


class StatutControle(str, Enum):
    CONFORME = "conforme"
    ALERTE = "alerte"
    INDISPONIBLE = "indisponible"
    DONNEES_INSUFFISANTES = "donnees_insuffisantes"


class NiveauRisque(str, Enum):
    FAIBLE = "faible"
    MOYEN = "moyen"
    ELEVE = "eleve"
    INDETERMINE = "indetermine"


class ConfigurationRisqueFacture(BaseModel):
    minimum_factures_historique: int = Field(default=5, ge=2, le=100)
    limite_historique: int = Field(default=500, ge=5, le=5000)
    zscore_surveillance: float = Field(default=2, gt=0, le=10)
    zscore_renforce: float = Field(default=3, gt=0, le=10)
    tolerance_montant_doublon_pct: float = Field(default=1, ge=0, le=20)
    ecart_dates_doublon_jours: int = Field(default=30, ge=0, le=365)
    similarite_numero_doublon: float = Field(default=0.8, ge=0.5, le=1)
    points_rib_different: int = Field(default=40, ge=0, le=100)
    points_montant_surveillance: int = Field(default=10, ge=0, le=100)
    points_montant_renforce: int = Field(default=20, ge=0, le=100)
    points_urgence_suspecte: int = Field(default=10, ge=0, le=100)
    points_instruction_contournement: int = Field(default=20, ge=0, le=100)
    points_fournisseur_recent: int = Field(default=10, ge=0, le=100)
    seuil_risque_moyen: int = Field(default=30, ge=0, le=100)
    seuil_risque_eleve: int = Field(default=60, ge=1, le=100)

    @model_validator(mode="after")
    def verifier_seuils(self):
        if self.zscore_renforce < self.zscore_surveillance:
            raise ValueError(
                "Le seuil Z-score renforcé doit être supérieur ou égal "
                "au seuil de surveillance."
            )
        if self.seuil_risque_eleve <= self.seuil_risque_moyen:
            raise ValueError(
                "Le seuil de risque élevé doit dépasser le seuil moyen."
            )
        return self


class ResultatControleRisque(BaseModel):
    controle: str
    statut: StatutControle
    resume: str
    points_risque: int = Field(default=0, ge=0, le=100)
    details: dict = Field(default_factory=dict)


class DoublonFacturePotentiel(BaseModel):
    facture_id: int
    numero_facture: str
    date_facture: str | None = None
    montant_ttc: float
    devise: str | None = None
    similarite_numero: float
    meme_montant: bool
    date_proche: bool
    doublon_exact: bool
    statut_paiement: str = "inconnu"


class ReponseAnalyseRisqueFacture(BaseModel):
    facture_id: int
    numero_facture: str
    fournisseur: str
    montant_ttc: float
    devise: str
    score_risque: int = Field(ge=0, le=100)
    maximum_points_evalues: int = Field(ge=0, le=100)
    niveau_risque: NiveauRisque
    evaluation_complete: bool
    controles: list[ResultatControleRisque]
    doublons_potentiels: list[DoublonFacturePotentiel]
    statut_paiement: str = "inconnu"
    blocage_recommande: bool
    blocage_effectif: bool = False
    paiement_autorise_par_analyse: bool = False
    recommandations: list[str]
    avertissements: list[str]
