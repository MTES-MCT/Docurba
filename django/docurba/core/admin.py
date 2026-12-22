# ruff: noqa: ARG002
# ruff: noqa: ANN001
# ruff: noqa: RUF012
from typing import Any

from django.contrib import admin, messages
from django.contrib.admin import ActionLocation
from django.core.exceptions import ValidationError
from django.db import models
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.html import format_html

import docurba.utils.admin as admin_utils
from docurba.core import enums as core_enums
from docurba.core import models as core_models


@admin.register(core_models.Collectivite)
class CollectiviteAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "code_insee",
        "siren",
        "type",
        "competence_plan",
        "competence_schema",
    )
    list_display_links = ("__str__",)
    list_filter = ("type", "competence_plan", "competence_schema", "departement")
    search_fields = ("nom", "code_insee", "siren")
    readonly_fields = (
        "commune",
        "siren",
        "code_insee",
        "type",
        "nom",
        "departement",
    )
    fields = [
        *readonly_fields,
        "competence_plan",
        "competence_schema",
    ]

    def has_add_permission(self, request) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(core_models.Commune)
class CommuneAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "code_insee",
        "type",
        "competence_plan",
        "competence_schema",
    )
    list_display_links = ("__str__",)
    list_filter = ("type", "competence_plan", "competence_schema", "departement")
    search_fields = (
        "nom",
        "code_insee",
    )
    readonly_fields = ("code_insee",)
    fields = [
        *readonly_fields,
    ]

    change_form_template = "admin/core/commune/procedures.html"

    def get_extra_context(self, object_id) -> dict:
        commune = get_object_or_404(
            core_models.Commune.objects.prefetch_related(
                models.Prefetch(
                    "procedures",
                    core_models.Procedure.objects.filter_principale()
                    .exclude_archived()
                    .order_by("doc_type", "-created_at"),
                )
            ),
            pk=object_id,
        )
        procedures = commune.procedures.all()
        for procedure in procedures:
            procedure.is_opposable = commune.is_opposable(procedure)
        return {"procedures": procedures}

    # We cant use inlines here as they only work with ForeignKey and not with ForeignObject (CommuneProcedure.commune)
    def change_view(
        self, request, object_id, form_url="", extra_context=None
    ) -> HttpResponse:
        extra_context = extra_context or {}
        extra_context.update(self.get_extra_context(admin.utils.unquote(object_id)))
        return super().change_view(
            request,
            object_id,
            form_url,
            extra_context=extra_context,
        )

    def get_queryset(self, request) -> models.QuerySet:
        queryset = super().get_queryset(request)
        return queryset.prefetch_related(
            models.Prefetch(
                "procedures",
                core_models.Procedure.objects.filter_principale().exclude_archived(),
            )
        )

    def get_readonly_fields(self, request, obj=None) -> tuple[str]:
        readonly = super().get_readonly_fields(request, obj)

        return (*readonly, "code_etat_simplifie", "code_etat_complet")

    @admin.display(description="Code état Simplifié")
    def code_etat_simplifie(self, obj) -> str:
        return f"{obj.code_etat_simplifie} - {obj.libelle_code_etat_simplifie}"

    @admin.display(description="Code état Complet")
    def code_etat_complet(self, obj) -> str:
        return f"{obj.code_etat_complet} - {obj.libelle_code_etat_complet}"


class ProcedurePerimetreInline(admin.TabularInline):
    model = core_models.Procedure.perimetre.through
    readonly_fields = (
        "collectivite_code",
        "collectivite_type",
        "opposable",
        "departement",
        "created_at",
        "added_at",
    )
    fields = [
        *readonly_fields,
    ]

    def get_queryset(self, request) -> models.QuerySet:
        queryset = super().get_queryset(request)
        return queryset.select_related(
            "procedure",
        )

    def has_add_permission(self, *args: list, **kwargs: dict) -> bool:
        return False

    def has_delete_permission(self, *args: list, **kwargs: dict) -> bool:
        return False

    def has_change_permission(self, *args: list, **kwargs: dict) -> bool:
        return False


class EventsInline(admin.TabularInline):
    model = core_models.Event
    show_change_link = True
    autocomplete_fields = ("profile",)
    readonly_fields = (
        "id",
        "type",
        "event_type",
        "date_evenement",
        "visibility",
        "is_valid",
        "from_sudocuh",
        "archived_at",
    )
    fields = [
        *readonly_fields,
        *autocomplete_fields,
    ]

    def get_queryset(self, request) -> models.QuerySet:
        queryset = super().get_queryset(request)
        return queryset.select_related("event_type").order_by(
            "-date_evenement",
        )

    def has_add_permission(self, *args: list, **kwargs: dict) -> bool:
        return False

    def has_delete_permission(self, *args: list, **kwargs: dict) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        if obj and bool(obj.from_sudocuh):
            return False
        return super().has_change_permission(request, obj)


class TopicsFilter(admin.SimpleListFilter):
    title = "objet"
    parameter_name = "topic"

    def lookups(self, request, model_admin) -> list[tuple[str, Any]]:
        return [
            (topic.name, topic.display_name)
            for topic in core_models.Topic.objects.all()
        ]

    def queryset(self, request, queryset) -> models.QuerySet[Any]:
        if not self.value():
            return queryset
        return queryset.filter(topics__name=self.value())


class CollectiviteTypeFilter(admin.SimpleListFilter):
    title = "type de la collectivité porteuse"
    parameter_name = "collectivite_type"

    def lookups(self, request, model_admin) -> list[tuple[str, Any]]:
        return core_enums.TypeCollectivite.choices

    def queryset(self, request, queryset) -> models.QuerySet[Any]:
        if not self.value():
            return queryset
        return queryset.filter(collectivite_porteuse__type=self.value())


class ProjectSharingInline(admin.TabularInline):
    show_change_link = True
    model = core_models.ProjectSharing
    readonly_fields = (
        "created_at",
        "user_email",
        "shared_by",
    )
    fields = [
        *readonly_fields,
    ]

    def get_queryset(self, request) -> models.QuerySet:
        queryset = super().get_queryset(request)
        return queryset.select_related(
            "shared_by",
        )

    def has_add_permission(self, *args: list, **kwargs: dict) -> bool:
        return False

    def has_delete_permission(self, *args: list, **kwargs: dict) -> bool:
        return False

    def has_change_permission(self, *args: list, **kwargs: dict) -> bool:
        return False


class TopicsInline(admin.TabularInline):
    show_change_link = True
    extra = 1
    model = core_models.ProcedureTopic
    readonly_fields = ("created_at",)
    fields = [
        *readonly_fields,
        "topic",
        "comment",
    ]

    def get_queryset(self, request) -> models.QuerySet:
        queryset = super().get_queryset(request)
        return queryset.select_related(
            "topic",
        )


@admin.register(core_models.Project)
class ProjectAdmin(admin.ModelAdmin):
    search_fields = [
        "id",
        "owner__email",
    ]
    inlines = [
        ProjectSharingInline,
    ]

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(core_models.ProjectSharing)
class ProjectSharingAdmin(admin.ModelAdmin):
    search_fields = [
        "id",
        "shared_by__email",
        "user_email",
        "project__id",
    ]
    list_display = ("created_at", "user_email", "shared_by", "project")

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def get_queryset(self, request) -> models.QuerySet:
        return super().get_queryset(request).select_related("project", "shared_by")


class ProcedureStatusFilter(admin.SimpleListFilter):
    title = "Statut"
    parameter_name = "status"

    def lookups(self, request, model_admin) -> list[tuple[str, Any]]:
        return core_enums.ProcedureStatusChoices.choices

    def queryset(self, request, queryset) -> models.QuerySet[Any]:
        if not self.value():
            return queryset
        return queryset.with_last_event_impact().filter(last_event_impact=self.value())


@admin.register(core_models.Procedure)
class ProcedureAdmin(admin_utils.ViewOnSiteMixin, admin.ModelAdmin):
    save_on_top = True
    readonly_fields = (
        "doc_type",
        "id",
        "collectivite_porteuse_id",
        "from_sudocuh",
        "type",
        "parente",
        "statut",
        "commentaire",
        "current_perimetre",
        "is_principale",
        "started_before_huwart_law",
        "archived",
    )
    raw_id_fields = ("project",)
    autocomplete_fields = (
        "collectivite_porteuse",
        "owner",
        "last_updated_by",
    )
    list_filter = (
        ("parente", admin.EmptyFieldListFilter),
        ("name", admin.EmptyFieldListFilter),
        ("name_complement", admin.EmptyFieldListFilter),
        ("archived", admin.BooleanFieldListFilter),
        "type",
        ProcedureStatusFilter,
        "vaut_PDM",
        "vaut_SCoT",
        "vaut_PLH",
        "started_before_huwart_law",
        "doc_type",
        CollectiviteTypeFilter,
        TopicsFilter,
    )
    inlines = [ProcedurePerimetreInline, EventsInline, TopicsInline]
    list_editable = (
        "custom_zone_name",
        "name_complement",
        "numero",
    )
    list_display_links = [
        "__str__",
    ]
    list_display = (
        *list_display_links,
        "view_on_site_list",
        "events",
        *list_editable,
    )
    search_fields = (
        "pk",
        "owner__email",
        "last_updated_by__email",
    )
    fields = [
        *autocomplete_fields,
        "numero",
        "custom_zone_name",
        "name_complement",
        "soft_delete",
        "vaut_SCoT",
        "vaut_PDM",
        "vaut_PLH",
        "base_doc_type",
        *readonly_fields,
        *raw_id_fields,
    ]

    def has_add_permission(self, request: object) -> bool:
        return False

    def get_queryset(self, request) -> models.QuerySet:
        queryset = super().get_queryset(request)
        return queryset.select_related("collectivite_porteuse").prefetch_related(
            "perimetre",
            models.Prefetch(
                "event_set",
                core_models.Event.objects.select_related("event_type"),
            ),
        )

    @admin.display(description="Evènements")
    def events(self, obj) -> str:
        return format_html(
            '<a href="{}" target="_blank">Voir</a>',
            reverse("admin:core_event_changelist", query={"procedure": obj.id}),
        )


@admin.register(core_models.Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("display_name", "ui_rank")
    fields = ["display_name", "ui_rank"]

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(core_models.EventType)
class EventTypeAdmin(admin.ModelAdmin):
    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )
    editable_fields = (
        "document_type",
        "name",
        "sudocuh_code",
        "sudocuh_name",
        "is_structuring",
        "impact",
        "category",
        "scope_list",
        "scope_sugg",
        "is_active",
        "order",
    )
    fields = (*editable_fields, *readonly_fields)
    list_editable = (
        "is_structuring",
        "impact",
        "category",
        "scope_list",
        "scope_sugg",
        "is_active",
        "order",
    )
    list_display = (
        "__str__",
        "sudocuh_code",
        "sudocuh_name",
        *list_editable,
    )
    list_filter = ("document_type", "is_structuring", "impact", "category", "is_active")
    search_fields = ("name", "sudocuh_name", "sudocuh_code")

    def get_queryset(self, request) -> models.QuerySet:
        return self.model.objects.get_queryset()

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(core_models.Event)
class EventAdmin(admin.ModelAdmin):
    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
        "project",
        "attachements",
        "archived_at",
        # Data imported from Sudocuh
        "is_valid",
        "from_sudocuh_procedure_id",
    )
    raw_id_fields = ("event_type", "procedure")
    list_display = (
        "id",
        "event_type",
        "type",
        "date_evenement",
        "is_valid",
        "visibility",
        "from_sudocuh",
        "created_at",
        "archived_at",
    )
    list_filter = ("archived_at", "code")
    search_fields = (
        "id",
        "procedure__id",
        "profile__email",
        "archived_by__email",
        "event_type__name",
        "event_type__sudocuh_name",
        "event_type__sudocuh_code",
    )
    autocomplete_fields = (
        "profile",
        "archived_by",
    )
    historized_fields = (
        "type",
        "code",
        "date_evenement",
        "description",
        "from_sudocuh",
    )
    fields = [
        "visibility",
        *autocomplete_fields,
        *raw_id_fields,
        *historized_fields,
        *readonly_fields,
    ]
    # TODO: re-enable these actions after moving logic for computing procedure status in django  # noqa: FIX002
    # actions = ["archive", "unarchive"]  # noqa: ERA001

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request: object, obj=None) -> bool:
        return super().has_change_permission(request, obj)

    def get_queryset(self, request) -> models.QuerySet:
        queryset = super().get_queryset(request)
        return queryset.select_related("event_type")

    @admin.action(
        location=[ActionLocation.CHANGE_FORM, ActionLocation.CHANGE_LIST],
        permissions=["change"],
        description="Archiver",
        description_plural="Archiver les évènements sélectionnés",
    )
    def archive(self, request, queryset) -> None:
        try:
            updated = queryset.archive(archived_by=request.user.profile)
            self.message_user(
                request,
                f"{updated} évènements ont été archivés",
                messages.SUCCESS,
            )
        except ValidationError:
            self.message_user(
                request,
                "Seul un utilisateur ayant un profil valide peut archiver un évènement",
                messages.ERROR,
            )

    @admin.action(
        location=[ActionLocation.CHANGE_FORM, ActionLocation.CHANGE_LIST],
        permissions=["change"],
        description="Désarchiver",
        description_plural="Désarchiver les évènements sélectionnés",
    )
    def unarchive(self, request, queryset) -> None:
        updated = queryset.unarchive()
        self.message_user(
            request,
            f"{updated} évènements ont été désarchivés",
            messages.SUCCESS,
        )
