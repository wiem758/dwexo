import csv
from calendar import monthrange
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from io import StringIO

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from mcp_server.schemas.priorite_factures_schemas import FactureOCR
from mcp_server.schemas.tax_declaration_schemas import (
    FactureAchatFiscal,
    FactureNonAnalysable,
    IndicateurFiscal,
    ReponsePreparationTVA,
    StatutFiscal,
    TotauxAchatParDevise,
)
from mcp_server.services.facture_repository import facture_repository


_CENT = Decimal("0.001")
_TOLERANCE_COHERENCE = Decimal("0.01")


def _decimal(value: float | int | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _date_stockage(value) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


class TaxDeclarationService:
    def __init__(self, repository=facture_repository):
        self.repository = repository

    async def preparer(
        self,
        db: AsyncSession,
        mois: int,
        annee: int,
    ) -> ReponsePreparationTVA:
        if not 1 <= mois <= 12:
            raise ValueError("Le mois doit être compris entre 1 et 12.")
        if not 2000 <= annee <= 2100:
            raise ValueError("L'année doit être comprise entre 2000 et 2100.")

        debut = date(annee, mois, 1)
        fin = date(annee, mois, monthrange(annee, mois)[1])
        rows = await self.repository.lister_sur_periode(
            db,
            date_debut=debut,
            date_fin=fin,
        )

        factures = []
        factures_invalides = []
        par_devise: dict[str, dict] = {}
        for row in rows:
            try:
                donnees = row.get("donnees_ocr")
                facture = FactureOCR.model_validate(donnees)
            except (ValidationError, TypeError) as exc:
                donnees = row.get("donnees_ocr")
                if not isinstance(donnees, dict):
                    donnees = {}
                erreurs = (
                    exc.errors()
                    if isinstance(exc, ValidationError)
                    else [{"msg": "Données OCR absentes ou invalides."}]
                )
                factures_invalides.append(
                    FactureNonAnalysable(
                        facture_id=row["facture_id"],
                        numero_facture=donnees.get("numero_facture"),
                        fournisseur=donnees.get("fournisseur"),
                        erreurs=[
                            str(erreur.get("msg", "Champ OCR invalide."))
                            for erreur in erreurs
                        ],
                    )
                )
                continue

            date_facture = facture.date_facture
            date_utilisee = date_facture or _date_stockage(
                row.get("date_creation")
            )
            devise = (facture.devise or row.get("devise") or "").upper() or None
            montant_ht = _decimal(facture.montant_ht)
            montant_tva = _decimal(facture.montant_tva)
            montant_ttc = _decimal(facture.montant_ttc)
            anomalies = []

            if date_facture is None:
                anomalies.append(
                    "Date de facture absente; la date d'enregistrement sert "
                    "uniquement à sélectionner la période."
                )
            if devise is None:
                anomalies.append("Devise absente ou non confirmée.")
            if montant_ht is None:
                anomalies.append("Montant HT absent.")
            if montant_tva is None:
                anomalies.append("Montant TVA absent.")
            if montant_ttc is None:
                anomalies.append("Montant TTC absent.")
            if facture.champs_a_verifier:
                anomalies.append(
                    "Champs signalés par l'OCR : "
                    + ", ".join(facture.champs_a_verifier)
                )

            taux_observe = None
            if montant_ht is not None and montant_tva is not None:
                if montant_ht > 0:
                    taux_observe = (
                        montant_tva / montant_ht * Decimal("100")
                    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if (
                montant_ht is not None
                and montant_tva is not None
                and montant_ttc is not None
            ):
                ecart_ttc = abs(montant_ht + montant_tva - montant_ttc)
                if ecart_ttc > _TOLERANCE_COHERENCE:
                    anomalies.append(
                        "Le contrôle arithmétique HT + TVA ne correspond pas "
                        f"au TTC (écart {ecart_ttc} {devise or ''}); vérifier "
                        "remises, frais ou autres lignes."
                    )

            statut = (
                StatutFiscal.PARTIEL if anomalies else StatutFiscal.A_VERIFIER
            )
            factures.append(
                FactureAchatFiscal(
                    facture_id=row["facture_id"],
                    numero_facture=facture.numero_facture,
                    fournisseur=facture.fournisseur,
                    date_facture=date_facture,
                    date_utilisee_pour_periode=date_utilisee,
                    date_facture_absente=date_facture is None,
                    devise=devise,
                    montant_ht=montant_ht,
                    montant_tva_facture=montant_tva,
                    montant_ttc=montant_ttc,
                    taux_tva_observe_pct=taux_observe,
                    champs_ocr_a_verifier=facture.champs_a_verifier,
                    anomalies=anomalies,
                    statut=statut,
                )
            )

            cle_devise = devise or "NON_RENSEIGNEE"
            totaux = par_devise.setdefault(
                cle_devise,
                {
                    "nombre": 0,
                    "nombre_ht": 0,
                    "nombre_tva": 0,
                    "nombre_ttc": 0,
                    "ht": Decimal("0"),
                    "tva": Decimal("0"),
                    "ttc": Decimal("0"),
                },
            )
            totaux["nombre"] += 1
            for champ, valeur in (
                ("ht", montant_ht),
                ("tva", montant_tva),
                ("ttc", montant_ttc),
            ):
                if valeur is None:
                    continue
                totaux[f"nombre_{champ}"] += 1
                totaux[champ] += valeur

        totaux_par_devise = [
            TotauxAchatParDevise(
                devise=devise,
                nombre_factures=totaux["nombre"],
                nombre_ht_renseigne=totaux["nombre_ht"],
                nombre_tva_renseignee=totaux["nombre_tva"],
                nombre_ttc_renseigne=totaux["nombre_ttc"],
                total_ht=(
                    totaux["ht"].quantize(_CENT)
                    if totaux["nombre_ht"]
                    else None
                ),
                total_tva_facturee=(
                    totaux["tva"].quantize(_CENT)
                    if totaux["nombre_tva"]
                    else None
                ),
                total_ttc=(
                    totaux["ttc"].quantize(_CENT)
                    if totaux["nombre_ttc"]
                    else None
                ),
                tva_facturee_complete=(
                    totaux["nombre_tva"] == totaux["nombre"]
                ),
            )
            for devise, totaux in sorted(par_devise.items())
        ]
        tva_achats = [
            IndicateurFiscal(
                statut=(
                    StatutFiscal.PARTIEL
                    if not totaux.tva_facturee_complete
                    else StatutFiscal.A_VERIFIER
                ),
                montant=totaux.total_tva_facturee,
                devise=totaux.devise,
                explication=(
                    "Somme de la TVA explicitement extraite des factures "
                    "d'achat; ce montant n'est pas confirmé comme déductible."
                    if totaux.tva_facturee_complete
                    else "Somme partielle : certaines factures n'ont pas de "
                    "montant de TVA exploitable."
                ),
            )
            for totaux in totaux_par_devise
        ]

        avertissements = [
            "Cette préparation porte uniquement sur les factures d'achat OCR "
            "enregistrées dans DWEXO pour la période.",
            "Les taux observés sont dérivés de HT/TVA présents sur la facture; "
            "aucun taux légal n'est appliqué ni validé.",
            "La TVA facturée sur les achats n'est pas automatiquement une TVA "
            "déductible; l'éligibilité fiscale doit être vérifiée.",
            "Les factures de vente ne sont pas connectées : la TVA collectée "
            "et la TVA nette à payer ne peuvent pas être calculées.",
            "Aucune règle de retenue à la source n'est configurée; le montant "
            "à retenir n'est pas calculé.",
            "Ce rapport est préparatoire; il ne constitue pas une déclaration "
            "fiscale et ne la dépose pas.",
        ]
        if not rows:
            avertissements.append(
                "Aucune facture d'achat OCR enregistrée pour cette période."
            )
        if factures_invalides:
            avertissements.append(
                f"{len(factures_invalides)} facture(s) ont des données OCR "
                "invalides et sont exclues des totaux."
            )

        factures_a_verifier = sum(
            facture.statut != StatutFiscal.CALCULE
            for facture in factures
        ) + len(factures_invalides)

        return ReponsePreparationTVA(
            mois=mois,
            annee=annee,
            debut_periode=debut,
            fin_periode=fin,
            nombre_factures_achats=len(factures),
            nombre_factures_non_analysables=len(factures_invalides),
            totaux_achats_par_devise=totaux_par_devise,
            tva_collectee=IndicateurFiscal(
                statut=StatutFiscal.NON_DISPONIBLE,
                explication="Les factures de vente ne sont pas disponibles.",
            ),
            tva_facturee_sur_achats=tva_achats,
            tva_deductible=IndicateurFiscal(
                statut=StatutFiscal.NON_CALCULABLE,
                explication="L'éligibilité à la déduction et les règles "
                "fiscales applicables ne sont pas configurées.",
            ),
            tva_a_payer=IndicateurFiscal(
                statut=StatutFiscal.NON_CALCULABLE,
                explication="Impossible de calculer TVA collectée moins TVA "
                "déductible avec les sources disponibles.",
            ),
            retenue_a_la_source=IndicateurFiscal(
                statut=StatutFiscal.NON_CALCULABLE,
                explication="Les factures OCR et les règles fiscales "
                "configurées ne fournissent pas les données de retenue.",
            ),
            factures=factures,
            factures_non_analysables=factures_invalides,
            nombre_factures_a_verifier=factures_a_verifier,
            statut_preparation=StatutFiscal.PARTIEL,
            avertissements=avertissements,
        )

    @staticmethod
    def exporter_csv(rapport: ReponsePreparationTVA) -> str:
        output = StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(
            [
                "Section",
                "Facture",
                "Tiers",
                "Date",
                "Devise",
                "Montant HT",
                "TVA facturee",
                "Montant TTC",
                "Statut",
                "Anomalies",
            ]
        )
        for total in rapport.totaux_achats_par_devise:
            writer.writerow(
                [
                    "Synthese achats",
                    "",
                    "",
                    "",
                    total.devise,
                    total.total_ht,
                    total.total_tva_facturee,
                    total.total_ttc,
                    "complet" if total.tva_facturee_complete else "partiel",
                    "",
                ]
            )
        for facture in rapport.factures:
            writer.writerow(
                [
                    "Facture achat",
                    facture.numero_facture,
                    facture.fournisseur,
                    facture.date_facture or facture.date_utilisee_pour_periode,
                    facture.devise,
                    facture.montant_ht,
                    facture.montant_tva_facture,
                    facture.montant_ttc,
                    facture.statut.value,
                    " | ".join(facture.anomalies),
                ]
            )
        for facture in rapport.factures_non_analysables:
            writer.writerow(
                [
                    "Facture non analysable",
                    facture.numero_facture or facture.facture_id,
                    facture.fournisseur,
                    "",
                    "",
                    "",
                    "",
                    "",
                    "a_verifier",
                    " | ".join(facture.erreurs),
                ]
            )
        writer.writerow(
            [
                "Indicateur",
                "TVA collectee",
                "",
                "",
                "",
                "",
                "",
                "",
                rapport.tva_collectee.statut.value,
                rapport.tva_collectee.explication,
            ]
        )
        writer.writerow(
            [
                "Indicateur",
                "TVA deductible",
                "",
                "",
                "",
                "",
                "",
                "",
                rapport.tva_deductible.statut.value,
                rapport.tva_deductible.explication,
            ]
        )
        writer.writerow(
            [
                "Indicateur",
                "TVA a payer",
                "",
                "",
                "",
                "",
                "",
                "",
                rapport.tva_a_payer.statut.value,
                rapport.tva_a_payer.explication,
            ]
        )
        writer.writerow(
            [
                "Indicateur",
                "Retenue a la source",
                "",
                "",
                "",
                "",
                "",
                "",
                rapport.retenue_a_la_source.statut.value,
                rapport.retenue_a_la_source.explication,
            ]
        )
        return output.getvalue()


tax_declaration_service = TaxDeclarationService()
