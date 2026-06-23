# ruff: noqa: ARG002

import functools

from django.db.models import Q, QuerySet
from django.forms import MultipleChoiceField
from django_filters import rest_framework as filters

from docurba.core import enums as core_enums
from docurba.core import models as core_models


class DepartementRegionFilterSet(filters.FilterSet):
    departement = filters.ModelMultipleChoiceFilter(
        field_name="departement__code_insee",
        to_field_name="code_insee",
        queryset=core_models.Departement.objects.all(),
    )
    region = filters.ModelMultipleChoiceFilter(
        field_name="departement__region__code_insee",
        to_field_name="code_insee",
        queryset=core_models.Region.objects.all(),
    )
    fields = (
        "departement",
        "region",
    )


# NOTE(cms): we could use the english word "jurisdiction"
# that has the same meaning as "compétence" in French
# but "compétence" is widely used in the existing code.
# Let's bring everything in Django first so that we can quietly
# rename it lately.
COMPETENCES_CHOICES = (
    ("plan", "Plan"),
    ("schema", "Schéma"),
)


class NoValidationMultipleField(MultipleChoiceField):
    def validate(self, value: str) -> None:
        pass


class NoValidationMultipleFilter(filters.MultipleChoiceFilter):
    field_class = NoValidationMultipleField


class CollectiviteFilter(DepartementRegionFilterSet):
    type = filters.MultipleChoiceFilter(
        field_name="type", choices=core_enums.TypeCollectivite
    )
    codes_siren = NoValidationMultipleFilter(
        label="Codes SIREN",
        field_name="siren",
    )
    codes_insee = NoValidationMultipleFilter(
        label="Codes INSEE",
        field_name="code_insee",
    )
    without_communes = filters.BooleanFilter(
        label="Sans les communes", method="_without_communes"
    )
    competence = filters.MultipleChoiceFilter(
        label="Compétence",
        method="_filter_competences",
        choices=COMPETENCES_CHOICES,
    )
    trouvable = filters.BooleanFilter(label="trouvable", method="_searchable")

    class Meta:
        model = core_models.Collectivite
        fields = (
            "type",
            "codes_siren",
            "codes_insee",
            "competence",
            *DepartementRegionFilterSet.fields,
        )

    def _filter_competences(
        self, queryset: QuerySet, name: str, values: str
    ) -> QuerySet:
        if not values:
            return queryset
        queries = []
        for value in values:
            if value == "plan":
                queries.append(Q(competence_plan=True))
            if value == "schema":
                queries.append(Q(competence_schema=True))

        return queryset.filter(functools.reduce(Q.__or__, queries))

    def _without_communes(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        if not value:
            return queryset
        commune_types = core_enums.TypeCollectivite.communes()
        return queryset.exclude(type__in=commune_types)

    def _searchable(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        # NOTE(cms): this logic is borrowed from the convertCSVInputsToReferentiels.js script,
        # in the docurba-geo repository,
        # which was used to create the JSON files overused everywhere in the project.
        # https://github.com/MTES-MCT/docurba-geo/blob/main/convertCSVInputsToReferentiels.js#L248-L263
        # I think it may be called `Collectivite.can_create_procedure` but I'm not sure yet
        # if it's the right name. That's why it's here for the moment, and not in the model.
        if not value:
            return queryset
        return queryset.filter(
            Q(competence_plan=True)
            | Q(competence_schema=True)
            | Q(type__in=["COM", *core_enums.TypeCollectivite.epci_fiscalite_propre()])
        )


class CommuneFilter(DepartementRegionFilterSet):
    type = filters.MultipleChoiceFilter(
        field_name="type", choices=core_enums.TypeCollectivite.communes()
    )
    code = NoValidationMultipleFilter(field_name="code_insee")

    class Meta:
        model = core_models.Commune
        fields = ("type", "code", *DepartementRegionFilterSet.fields)


class EventTypeFilter(filters.FilterSet):
    class Meta:
        model = core_models.EventType
        fields = ("document_type",)


class EventFilter(filters.FilterSet):
    class Meta:
        model = core_models.Event
        fields = ("procedure",)


class ProcedureFilter(filters.FilterSet):
    communes_perimetre = NoValidationMultipleFilter(
        label="communes du périmètre", method="_communes_perimetre"
    )
    collectivites_porteuses = NoValidationMultipleFilter(
        label="collectivités porteuses", method="_collectivites_porteuses"
    )
    status = filters.MultipleChoiceFilter(
        label="Statut selon Nuxt",
        field_name="status",
        choices=core_enums.ProcedureStatusChoices,
    )
    is_principale = filters.BooleanFilter(
        label="procédures principales", method="_is_parent"
    )

    class Meta:
        model = core_models.Procedure
        fields = (
            "is_principale",
            "status",
            "communes_perimetre",
            "collectivites_porteuses",
        )

    def _collectivites_porteuses(
        self, queryset: QuerySet, name: str, sirens: list
    ) -> QuerySet:
        if not sirens:
            return queryset
        if not isinstance(sirens, list):
            msg = "%s should be a list."
            raise TypeError(msg, sirens)
        return queryset.filter(
            Q(collectivite_porteuse__siren__in=sirens)
            | Q(collectivite_porteuse__code_insee__in=sirens)
        )

    def _communes_perimetre(
        self, queryset: QuerySet, name: str, codes_insee: list
    ) -> QuerySet:
        if not codes_insee:
            return queryset
        if not isinstance(codes_insee, list):
            msg = "%s should be a list."
            raise TypeError(msg, codes_insee)
        return queryset.filter(perimetre__code_insee__in=codes_insee)

    def _is_parent(self, queryset: QuerySet, name: str, value: bool) -> QuerySet:  # noqa: FBT001
        if value is None:
            return queryset
        return queryset.filter(parente__isnull=value)
