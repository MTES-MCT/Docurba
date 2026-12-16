import logging
from csv import DictWriter
from datetime import date, datetime
from typing import ClassVar
from urllib.request import Request

from django.db import models
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from rest_framework import generics

from docurba.core.enums import (
    BaseDocumentType,
    ProcedureStatusChoices,
    TypeCollectivite,
)
from docurba.core.models import (
    Collectivite,
    Commune,
    Event,
    Procedure,
)
from docurba.utils.api.views import PublicAPIView
from docurba.utils.date import end_of_day

logger = logging.getLogger(__name__)


def _date_pivot(request: HttpRequest) -> datetime:
    return (
        end_of_day(date.fromisoformat(request.GET.get("avant")))
        if request.GET.get("avant")
        else Procedure.get_default_date_pivot()
    )


def format_date(value: datetime | None) -> str | None:
    if value:
        return value.strftime("%F")  # YYYY-MM-DD
    return None


CONCATENATED_TOPICS_AGGS = {
    "concatenated_topics_as_string": models.aggregates.StringAgg(
        "topics__display_name",
        delimiter=models.Value(","),
        order_by="topics__display_name",
    )
}


def queryset_events() -> models.QuerySet:
    return (
        Event.objects.filter_relevant()
        .filter(
            event_type__isnull=False,
        )
        .exclude(event_type__impact="", event_type__category="")
        .select_related("event_type")
    )


def queryset_procedures_principales(
    date_pivot: datetime,
) -> models.QuerySet:
    return (
        Procedure.objects.filter_principale()
        .exclude_archived()
        .with_date_pivot(date_pivot)
        .annotate(**CONCATENATED_TOPICS_AGGS)
        .prefetch_related(
            models.Prefetch("event_set", queryset_events()),
        )
    )


class PerimetresView(PublicAPIView, generics.GenericAPIView):
    def get(self, request: Request, *args, **kwargs) -> HttpResponse:  # noqa: ANN002, ANN003, ARG002
        try:
            date_pivot = _date_pivot(request)
        except ValueError:
            return HttpResponseBadRequest(
                "Le paramètre 'avant' doit être une date valide au format YYYY-MM-DD."
            )

        communes = (
            Commune.objects.only("type", "departement", "code_insee", "siren")
            .select_related("collectivite_ptr__code_insee", "collectivite_ptr__siren")
            .prefetch_related(
                models.Prefetch(
                    "procedures", queryset_procedures_principales(date_pivot)
                )
            )
            .order_by("code_insee", "siren")
        )
        if departement := request.GET.get("departement"):
            communes = communes.filter(departement__code_insee=departement)

        response = HttpResponse(content_type="text/csv;charset=utf-8")

        csv_writer = DictWriter(
            response,
            dialect="unix",
            fieldnames=[
                "annee_cog",
                "collectivite_code",
                "collectivite_type",
                "procedure_id",
                "type_document",
                "opposable",
            ],
        )
        csv_writer.writeheader()
        csv_writer.writerows(
            {
                "annee_cog": "2024",
                "collectivite_code": commune.code_insee or commune.siren,
                "collectivite_type": commune.type,
                "procedure_id": procedure.id,
                "type_document": procedure.dynamic_doc_type,
                "opposable": commune.is_opposable(procedure),
            }
            for commune in communes.iterator(chunk_size=1000)
            for procedure in commune.procedures.all()
            if not procedure.archived and procedure.parente_id is None
        )
        return response


class CommunePlans:
    CODE_ETAT_SIMPLIFIE_TO_LIBELLE: ClassVar[dict[str, str]] = {
        "99": "RNU",
        "91": "CC en élaboration",
        "92": "POS en élaboration",
        "93": "PLU en élaboration",
        "19": "CC approuvée",
        "11": "CC en révision",
        "13": "CC approuvée - PLU en élaboration",
        "29": "POS approuvé",
        "21": "POS approuvé - CC en élaboration",
        "22": "POS en révision ",
        "23": "POS approuvé - PLU en révision",
        "39": "PLU approuvé",
        "31": "PLU approuvé - CC en élaboration",
        "33": "PLU en révision",
    }

    CODE_ETAT_COMPLET_TO_LIBELLE: ClassVar[dict[str, str]] = {
        "1111": "CC approuvée - révision CC - Compétence commune",
        "1131": "CC approuvée - élaboration PLU - Compétence commune",
        "1199": "CC approuvée - aucune procédure en cours - Compétence commune",
        "1332": "CC-I sect approuvée - élaboration PLU-I",
        "1399": "CC-I sect approuvée - aucune procédure en cours",
        "1414": "CC approuvée - révision CC - Compétence EPCI",
        "1432": "CC approuvée - élaboration PLU-I",
        "1433": "CC approuvée - élaboration PLU-I sectoriel",
        "1434": "CC approuvée - élaboration PLU - Compétence EPCI",
        "1499": "CC approuvée - aucune procédure en cours - Compétence EPCI",
        "2131": "POS approuvé - révision de PLU - Compétence commune",
        "2199": "POS approuvé - aucune procédure en cours - Compétence commune",
        "2432": "POS approuvé - révision de PLU-I",
        "2499": "POS approuvé - aucune procédure en cours - Compétence EPCI",
        "3111": "PLU approuvé - élaboration CC - Compétence commune",
        "3131": "PLU approuvé - révision de PLU - Compétence commune",
        "3199": "PLU approuvé - aucune procédure en cours - Compétence commune",
        "3232": "PLU-I approuvé - révision de PLU-I",
        "3299": "PLU-I approuvé - aucune procédure en cours",
        "3332": "PLU-I sect approuvé - révision de PLU-I",
        "3333": "PLU-I sect approuvé - révision de PLU-I sectoriel",
        "3399": "PLU-I sect approuvé - aucune procédure en cours",
        "3432": "PLU approuvé - révision de PLU-I",
        "3433": "PLU approuvé - révision de PLU-I sectoriel",
        "3434": "PLU approuvé - révision de PLU - Compétence EPCI",
        "3499": "PLU approuvé - aucune procédure en cours - Compétence EPCI",
        "9911": "RNU - élaboration CC - Compétence commune",
        "9914": "RNU - élaboration CC - Compétence EPCI",
        "9931": "RNU - élaboration PLU - Compétence commune",
        "9932": "RNU - élaboration PLU-I",
        "9933": "RNU - élaboration PLU-I sectoriel",
        "9934": "RNU - élaboration PLU - Compétence EPCI",
        "9999": "RNU - aucune procédure en cours",
    }

    def __init__(self, commune: Commune) -> None:
        self.commune = commune
        procedures = (
            p
            for p in commune.procedures.all()
            if not p.archived and p.parente_id is None and not p.is_schema
        )
        self.plan_approuve = max(
            (
                p
                for p in procedures
                if p.statut
                in [
                    ProcedureStatusChoices.APPROUVE,
                    ProcedureStatusChoices.OPPOSABLE,
                ]
            ),
            key=lambda e: e.last_impactful_event().date_evenement,
            default=None,
        )
        self.plan_en_cours = max(
            (p for p in procedures if p.statut == ProcedureStatusChoices.EN_COURS),
            key=lambda e: e.last_impactful_event().date_evenement,
            default=None,
        )

    # TO be renamed territorial_authority_holder
    @property
    def collectivite_porteuse(self) -> Collectivite:
        if self.plan_en_cours:
            return self.plan_en_cours.collectivite_porteuse
        if self.plan_approuve:
            return self.plan_approuve.collectivite_porteuse
        return self.commune

    @property
    def collectivite_porteuse_code_insee(self) -> str:
        # The ID is is a SIREN or an insee code today
        # but this will change in the future when we will replace
        # the Collectivite.id by an UUID and when we will transfer
        # procedures from dead to alive organizations.
        if self.collectivite_porteuse:
            return self.collectivite_porteuse.code_insee
        collectivite_porteuse_id = None
        if self.plan_approuve:
            collectivite_porteuse_id = self.plan_approuve.collectivite_porteuse_id
        if self.plan_en_cours:
            collectivite_porteuse_id = self.plan_en_cours.collectivite_porteuse_id

        return collectivite_porteuse_id if len(collectivite_porteuse_id) == 5 else ""  # noqa: PLR2004

    @property
    def collectivite_porteuse_siren(self) -> str:
        # The ID is is a SIREN or an insee code today
        # but this will change in the future when we will replace
        # the Collectivite.id by an UUID and when we will transfer
        # procedures from dead to alive organizations.
        if self.collectivite_porteuse:
            return self.collectivite_porteuse.siren
        collectivite_porteuse_id = None
        if self.plan_approuve:
            collectivite_porteuse_id = self.plan_approuve.collectivite_porteuse_id
        if self.plan_en_cours:
            collectivite_porteuse_id = self.plan_en_cours.collectivite_porteuse_id

        return collectivite_porteuse_id if len(collectivite_porteuse_id) == 9 else ""  # noqa: PLR2004

    @property
    def code_etat_simplifie(self) -> str:
        code_type_approuve = (
            self.plan_approuve.type_document_code if self.plan_approuve else 9
        )
        code_type_en_cours = (
            self.plan_en_cours.type_document_code if self.plan_en_cours else 9
        )
        return f"{code_type_approuve}{code_type_en_cours}"

    @property
    def code_etat_complet(self) -> str:
        code_type_approuve = (
            self.plan_approuve.type_document_code if self.plan_approuve else 9
        )
        code_competence_approuve = (
            self.plan_approuve.competence_intercommunalite_code(
                self.collectivite_porteuse
            )
            if self.plan_approuve
            else 9
        )
        code_type_en_cours = (
            self.plan_en_cours.type_document_code if self.plan_en_cours else 9
        )
        code_competence_en_cours = (
            self.plan_en_cours.competence_intercommunalite_code(
                self.collectivite_porteuse
            )
            if self.plan_en_cours
            else 9
        )
        return f"{code_type_approuve}{code_competence_approuve}{code_type_en_cours}{code_competence_en_cours}"

    @property
    def libelle_code_etat_simplifie(self) -> str:
        return self.CODE_ETAT_SIMPLIFIE_TO_LIBELLE[self.code_etat_simplifie]

    @property
    def libelle_code_etat_complet(self) -> str:
        return self.CODE_ETAT_COMPLET_TO_LIBELLE.get(self.code_etat_complet, "")


class CommunesView(PublicAPIView, generics.GenericAPIView):
    def get(self, request: Request, *args, **kwargs) -> HttpResponse:  # noqa: ANN002, ANN003, ARG002
        try:
            date_pivot = _date_pivot(request)
        except ValueError:
            return HttpResponseBadRequest(
                "Le paramètre 'avant' doit être une date valide au format YYYY-MM-DD."
            )
        communes = (
            Commune.objects.filter(type=TypeCollectivite.COM)
            .annotate(
                is_nouvelle_annotation=models.Exists(
                    Commune.objects.filter(nouvelle_id=models.OuterRef("pk"))
                )
            )
            .prefetch_related(
                models.Prefetch(
                    "procedures",
                    queryset_procedures_principales(date_pivot).exclude_schemas(),
                )
            )
            .select_related(
                "departement__region",
                "intercommunalite__departement__region",
                "collectivite_ptr__code_insee",
                "collectivite_ptr__siren",
            )
            .order_by("code_insee", "siren")
        )
        if departement := request.GET.get("departement"):
            communes = communes.filter(departement__code_insee=departement)

        response = HttpResponse(content_type="text/csv;charset=utf-8")
        csv_writer = DictWriter(
            response,
            dialect="unix",
            fieldnames=[
                "annee_cog",
                # Commune
                "code_insee",
                "com_nom",
                "com_code_departement",
                "com_nom_departement",
                "com_code_region",
                "com_nom_region",
                "com_nouvelle",
                "epci_reg",
                "epci_region",
                "epci_dept",
                "epci_departement",
                "epci_type",
                "epci_nom",
                "epci_siren",
                # Collectivité Porteuse
                "collectivite_porteuse",
                "cp_type",
                "cp_code_region",
                "cp_lib_region",
                "cp_code_departement",
                "cp_nom_departement",
                "cp_nom",
                "cp_siren",
                "cp_code_insee",
                "plan_code_etat_simplifie",
                "plan_libelle_code_etat_simplifie",
                "plan_code_etat_complet",
                "plan_libelle_code_etat_complet",
                # "types_pc",
                # En cours
                "pc_docurba_id",
                "pc_num_procedure_sudocuh",
                "pc_nb_communes",
                "pc_type_document",
                "pc_type_procedure",
                "pc_date_prescription",
                "pc_date_arret_projet",
                "pc_date_pac",
                "pc_date_pac_comp",
                "pc_plui_valant_scot",
                "pc_pluih",
                "pc_sectoriel",
                "pc_pdu_tient_lieu",
                "pc_pdu_obligatoire",
                "pc_nom_sst",
                "pc_cout_sst_ht",
                "pc_cout_sst_ttc",
                "pc_objets",
                # Approuvée
                "pa_docurba_id",
                "pa_num_procedure_sudocuh",
                "pa_nb_communes",
                "pa_type_document",
                "pa_type_procedure",
                "pa_sectoriel",
                "pa_date_prescription",
                "pa_date_arret_projet",
                "pa_date_pac",
                "pa_date_pac_comp",
                "pa_date_approbation",
                "pa_annee_prescription",
                "pa_annee_approbation",
                "pa_date_executoire",
                "pa_delai_approbation",
                "pa_plui_valant_scot",
                "pa_pluih",
                "pa_pdu_tient_lieu",
                "pa_pdu_obligatoire",
                "pa_nom_sst",
                "pa_cout_sst_ht",
                "pa_cout_sst_ttc",
                "pa_objets",
            ],
        )

        def format_row(commune: Commune) -> dict[str, str]:
            plans = CommunePlans(commune)
            champs_commune = {
                "annee_cog": "2024",
                "code_insee": commune.code_insee,
                "com_nom": commune.nom,
                "com_code_departement": commune.departement.code_insee,
                "com_nom_departement": commune.departement.nom,
                "com_code_region": commune.departement.region.code_insee,
                "com_nom_region": commune.departement.region.nom,
                "com_nouvelle": commune.is_nouvelle_annotation,
                "collectivite_porteuse": plans.collectivite_porteuse_code_insee
                or plans.collectivite_porteuse_siren,
                "cp_type": getattr(plans.collectivite_porteuse, "type", None),
                "cp_code_region": (
                    plans.collectivite_porteuse.departement.region.code_insee
                    if plans.collectivite_porteuse
                    else None
                ),
                "cp_lib_region": (
                    plans.collectivite_porteuse.departement.region.nom
                    if plans.collectivite_porteuse
                    else None
                ),
                "cp_code_departement": (
                    plans.collectivite_porteuse.departement.code_insee
                    if plans.collectivite_porteuse
                    else None
                ),
                "cp_nom_departement": (
                    plans.collectivite_porteuse.departement.nom
                    if plans.collectivite_porteuse
                    else None
                ),
                "cp_nom": (
                    plans.collectivite_porteuse.nom
                    if plans.collectivite_porteuse
                    else None
                ),
                "cp_siren": plans.collectivite_porteuse_siren,
                "cp_code_insee": plans.collectivite_porteuse_code_insee,
                "plan_code_etat_simplifie": plans.code_etat_simplifie,
                "plan_libelle_code_etat_simplifie": plans.libelle_code_etat_simplifie,
                "plan_code_etat_complet": getattr(plans, "code_etat_complet", None),
                "plan_libelle_code_etat_complet": getattr(
                    plans, "libelle_code_etat_complet", None
                ),
            }

            champs_intercommunalite = {}
            if intercommunalite := commune.intercommunalite:
                champs_intercommunalite = {
                    "epci_reg": intercommunalite.departement.region.code_insee,
                    "epci_region": intercommunalite.departement.region.nom,
                    "epci_dept": intercommunalite.departement.code_insee,
                    "epci_departement": intercommunalite.departement.nom,
                    "epci_type": intercommunalite.type,
                    "epci_nom": intercommunalite.nom,
                    "epci_siren": intercommunalite.siren,
                }

            champs_en_cours = {}
            if plan_en_cours := plans.plan_en_cours:
                champs_en_cours = {
                    "pc_docurba_id": plan_en_cours.id,
                    "pc_num_procedure_sudocuh": plan_en_cours.from_sudocuh,
                    "pc_nb_communes": plan_en_cours.perimetre_without_deleguees_count,
                    "pc_type_document": plan_en_cours.dynamic_doc_type,
                    "pc_type_procedure": plan_en_cours.type,
                    "pc_date_prescription": format_date(
                        plan_en_cours.date_prescription
                    ),
                    "pc_date_arret_projet": format_date(
                        plan_en_cours.date_arret_projet
                    ),
                    "pc_date_pac": format_date(
                        plan_en_cours.date_porter_a_connaissance
                    ),
                    "pc_date_pac_comp": format_date(
                        plan_en_cours.date_porter_a_connaissance_complementaire
                    ),
                    "pc_plui_valant_scot": plan_en_cours.vaut_SCoT,
                    "pc_pluih": plan_en_cours.vaut_PLH,
                    "pc_sectoriel": plan_en_cours.is_sectoriel_consolide,
                    "pc_pdu_tient_lieu": plan_en_cours.vaut_PDM,
                    "pc_pdu_obligatoire": plan_en_cours.obligation_PDU,
                    "pc_nom_sst": plan_en_cours.maitrise_d_oeuvre
                    and plan_en_cours.maitrise_d_oeuvre["nomprestaexterne"],
                    "pc_cout_sst_ht": plan_en_cours.maitrise_d_oeuvre
                    and plan_en_cours.maitrise_d_oeuvre["coutplanht"],
                    "pc_cout_sst_ttc": plan_en_cours.maitrise_d_oeuvre
                    and plan_en_cours.maitrise_d_oeuvre["coutplanttc"],
                    "pc_objets": plan_en_cours.concatenated_topics_as_string,
                }

            champs_opposable = {}
            if plan_approuve := plans.plan_approuve:
                champs_opposable = {
                    "pa_docurba_id": plan_approuve.id,
                    "pa_num_procedure_sudocuh": plan_approuve.from_sudocuh,
                    "pa_nb_communes": plan_approuve.perimetre_without_deleguees_count,
                    "pa_type_document": plan_approuve.dynamic_doc_type,
                    "pa_type_procedure": plan_approuve.type,
                    "pa_sectoriel": plan_approuve.is_sectoriel_consolide,
                    "pa_date_prescription": format_date(
                        plan_approuve.date_prescription
                    ),
                    "pa_date_arret_projet": format_date(
                        plan_approuve.date_arret_projet
                    ),
                    "pa_date_pac": format_date(
                        plan_approuve.date_porter_a_connaissance
                    ),
                    "pa_date_pac_comp": format_date(
                        plan_approuve.date_porter_a_connaissance_complementaire
                    ),
                    "pa_date_approbation": format_date(plan_approuve.date_approbation),
                    "pa_annee_prescription": format_date(
                        plan_approuve.date_prescription
                    )
                    and plan_approuve.date_prescription.year,
                    "pa_annee_approbation": plan_approuve.date_approbation.year,
                    "pa_date_executoire": format_date(
                        plan_approuve.date_caractere_executoire
                    ),
                    "pa_delai_approbation": plan_approuve.delai_d_approbation,
                    "pa_plui_valant_scot": plan_approuve.vaut_SCoT,
                    "pa_pluih": plan_approuve.vaut_PLH,
                    "pa_pdu_tient_lieu": plan_approuve.vaut_PDM,
                    "pa_pdu_obligatoire": plan_approuve.obligation_PDU,
                    "pa_nom_sst": plan_approuve.maitrise_d_oeuvre
                    and plan_approuve.maitrise_d_oeuvre["nomprestaexterne"],
                    "pa_cout_sst_ht": plan_approuve.maitrise_d_oeuvre
                    and plan_approuve.maitrise_d_oeuvre["coutplanht"],
                    "pa_cout_sst_ttc": plan_approuve.maitrise_d_oeuvre
                    and plan_approuve.maitrise_d_oeuvre["coutplanttc"],
                    "pa_objets": plan_approuve.concatenated_topics_as_string,
                }
            return (
                champs_commune
                | champs_intercommunalite
                | champs_opposable
                | champs_en_cours
            )

        csv_writer.writeheader()
        csv_writer.writerows(
            format_row(commune) for commune in communes.iterator(chunk_size=1000)
        )
        return response


class ScotsView(PublicAPIView, generics.GenericAPIView):
    def queryset_procedures(self, date_pivot: datetime) -> models.QuerySet:
        return (
            Procedure.objects.exclude_archived()
            .filter_principale()
            .filter(
                doc_type="SCOT",
            )
            .with_date_pivot(date_pivot)
            .prefetch_related(
                models.Prefetch("event_set", queryset_events()),
            )
        )

    def queryset_portant_scot(self, date_pivot: datetime) -> models.QuerySet:
        return (
            Collectivite.objects.distinct()
            .filter(
                procedure__base_doc_type=BaseDocumentType.SCOT,
                procedure__parente=None,
                procedure__archived=False,
            )
            .select_related("departement__region")
            .prefetch_related(
                models.Prefetch(
                    "procedure_set",
                    self.queryset_procedures(date_pivot)
                    .annotate(**CONCATENATED_TOPICS_AGGS)
                    .order_by("created_at"),
                ),
                models.Prefetch(
                    "procedure_set__perimetre",
                    Commune.objects.select_related(
                        "departement__region",
                    ).prefetch_related(
                        models.Prefetch(
                            "procedures", self.queryset_procedures(date_pivot)
                        )
                    ),
                ),
            )
        )

    def _get_scots(
        self, collectivite: Collectivite
    ) -> list[tuple[Procedure | None, Procedure | None]]:
        """Retourne des tuples de la forme (scot approuve, scot en cours)."""
        procedures = (
            p
            for p in collectivite.procedure_set.all()
            if not p.archived and p.parente_id is None and p.doc_type == "SCOT"
        )
        scots_approuves = [
            p
            for p in procedures
            if p.statut
            in [ProcedureStatusChoices.APPROUVE, ProcedureStatusChoices.OPPOSABLE]
            # and any(commune.is_opposable(p) for commune in p.perimetre.all()) ???
        ]
        scots_en_cours = [
            p for p in procedures if p.statut == ProcedureStatusChoices.EN_COURS
        ]

        if len(scots_en_cours) > 1:
            logger.error(
                "Plusieurs SCoT en cours pour la collectivité %s",
                collectivite.code_insee,
            )

        scot_en_cours = scots_en_cours[0] if scots_en_cours else None

        if not scots_approuves and scot_en_cours:
            return [(None, scot_en_cours)]

        return [(scot_approuve, scot_en_cours) for scot_approuve in scots_approuves]

    def get(self, request: Request, *args, **kwargs) -> HttpResponse:  # noqa: ANN002, ANN003, ARG002
        try:
            date_pivot = _date_pivot(request)
        except ValueError:
            return HttpResponseBadRequest(
                "Le paramètre 'avant' doit être une date valide au format YYYY-MM-DD."
            )

        collectivites = self.queryset_portant_scot(date_pivot).order_by(
            "code_insee", "siren"
        )

        if departement := request.GET.get("departement"):
            collectivites = collectivites.filter(departement__code_insee=departement)

        response = HttpResponse(content_type="text/csv;charset=utf-8")
        csv_writer = DictWriter(
            response,
            dialect="unix",
            fieldnames=[
                "annee_cog",
                # Collectivité
                "scot_code_region",
                "scot_libelle_region",
                "scot_code_departement",
                "scot_lib_departement",
                "scot_codecollectivite",
                "scot_code_type_collectivite",
                "scot_nom_collectivite",
                # Approuvée
                "pa_id",
                "pa_nom_schema",
                "pa_noserie_procedure",
                "pa_scot_interdepartement",
                "pa_date_publication_perimetre",
                "pa_date_prescription",
                "pa_date_arret_projet",
                "pa_date_approbation",
                "pa_annee_approbation",
                "pa_date_fin_echeance",
                "pa_nombre_communes",
                "pa_objets",
                # En cours
                "pc_id",
                "pc_nom_schema",
                "pc_noserie_procedure",
                "pc_proc_elaboration_revision",
                "pc_scot_interdepartement",
                "pc_date_publication_perimetre",
                "pc_date_prescription",
                "pc_date_arret_projet",
                "pc_nombre_communes",
                "pc_objets",
            ],
        )

        def format_row(
            collectivite: Collectivite,
            scot_approuve: Procedure | None,
            scot_en_cours: Procedure | None,
        ) -> dict[str, str]:
            champs_groupement = {
                "annee_cog": "2024",
                "scot_code_region": collectivite.departement.region.code_insee,
                "scot_libelle_region": collectivite.departement.region.nom,
                "scot_code_departement": collectivite.departement.code_insee,
                "scot_lib_departement": collectivite.departement.nom,
                "scot_codecollectivite": collectivite.code_insee or collectivite.siren,
                "scot_code_type_collectivite": collectivite.type,
                "scot_nom_collectivite": collectivite.nom,
            }

            champs_opposable = {}
            if scot_approuve:
                champs_opposable = {
                    "pa_id": scot_approuve.id,
                    "pa_nom_schema": scot_approuve.computed_name,
                    "pa_noserie_procedure": scot_approuve.from_sudocuh,
                    "pa_scot_interdepartement": scot_approuve.is_interdepartemental,
                    "pa_date_publication_perimetre": format_date(
                        scot_approuve.date_publication_perimetre
                    ),
                    "pa_date_prescription": format_date(
                        scot_approuve.date_prescription
                    ),
                    "pa_date_arret_projet": format_date(
                        scot_approuve.date_arret_projet
                    ),
                    "pa_date_approbation": format_date(scot_approuve.date_approbation),
                    "pa_annee_approbation": scot_approuve.date_approbation.year,
                    "pa_date_fin_echeance": format_date(
                        scot_approuve.date_fin_echeance
                    ),
                    "pa_nombre_communes": len(scot_approuve.perimetre.all()),
                    "pa_objets": scot_approuve.concatenated_topics_as_string,
                }

            champs_en_cours = {}
            if scot_en_cours:
                champs_en_cours = {
                    "pc_id": scot_en_cours.id,
                    "pc_nom_schema": scot_en_cours.computed_name,
                    "pc_noserie_procedure": scot_en_cours.from_sudocuh,
                    "pc_proc_elaboration_revision": scot_en_cours.type,
                    "pc_scot_interdepartement": scot_en_cours.is_interdepartemental,
                    "pc_date_publication_perimetre": format_date(
                        scot_en_cours.date_publication_perimetre
                    ),
                    "pc_date_prescription": format_date(
                        scot_en_cours.date_prescription
                    ),
                    "pc_date_arret_projet": format_date(
                        scot_en_cours.date_arret_projet
                    ),
                    "pc_nombre_communes": len(scot_en_cours.perimetre.all()),
                    "pc_objets": scot_en_cours.concatenated_topics_as_string,
                }

            return champs_groupement | champs_opposable | champs_en_cours

        csv_writer.writeheader()
        csv_writer.writerows(
            format_row(collectivite, scot_approuve, scot_en_cours)
            for collectivite in collectivites.iterator(chunk_size=1000)
            for scot_approuve, scot_en_cours in self._get_scots(collectivite)
        )
        return response
