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


class IdFilterSet(filters.FilterSet):
    id = NoValidationMultipleFilter(field_name="id")
    fields = ("id",)


class CollectiviteFilter(IdFilterSet, DepartementRegionFilterSet):
    type = filters.MultipleChoiceFilter(
        field_name="type", choices=core_enums.TypeCollectivite
    )
    code_departement = NoValidationMultipleFilter(field_name="departement__code_insee")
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
            *IdFilterSet.fields,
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
        if not value:
            return queryset
        return queryset.that_can_hold_procedures()


class CommuneFilter(IdFilterSet, DepartementRegionFilterSet):
    type = filters.MultipleChoiceFilter(
        field_name="type", choices=core_enums.TypeCollectivite.communes()
    )
    code = NoValidationMultipleFilter(field_name="code_insee")

    class Meta:
        model = core_models.Commune
        fields = (
            "type",
            "code",
            *IdFilterSet.fields,
            *DepartementRegionFilterSet.fields,
        )


class EventTypeFilter(filters.FilterSet):
    ids = NoValidationMultipleFilter(
        label="Ids",
        field_name="id",
    )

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
    collectivites_codes = NoValidationMultipleFilter(
        label="procédures applicables sur ces collectivités (par code INSEE ou SIREN)",
        method="_collectivites_codes",
    )
    collectivites_ids = NoValidationMultipleFilter(
        label="procédures applicables sur ces collectivités (par ID de la collectivité)",
        method="_collectivites_ids",
    )
    collectivites_porteuses = NoValidationMultipleFilter(
        label="collectivités porteuses", method="_collectivites_porteuses"
    )
    departement = filters.Filter(
        label="procédures applicables sur ce département", method="_departement"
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

    def _collectivites_codes(
        self, queryset: QuerySet, name: str, codes: list
    ) -> QuerySet:
        if not codes:
            return queryset
        if not isinstance(codes, list):
            msg = "%s should be a list."
            raise TypeError(msg, codes)
        insee_codes = [code for code in codes if len(code) == 5]  # noqa: PLR2004
        siren_codes = [code for code in codes if len(code) > 5]  # noqa: PLR2004
        insee_codes.extend(
            core_models.MaterializedViewFlatMembership.objects.filter(
                group__siren__in=siren_codes,
                member_type=core_enums.TypeCollectivite.COM,
            ).values_list("member__code_insee", flat=True)
        )
        # Include delegated town's procedures
        insee_codes.extend(
            core_models.Commune.objects.filter(
                nouvelle__code_insee__in=insee_codes,
                type__in=[
                    core_enums.TypeCollectivite.COMA,
                    core_enums.TypeCollectivite.COMD,
                ],
            ).values_list("code_insee", flat=True)
        )
        return queryset.filter(Q(perimetre__code_insee__in=insee_codes)).distinct()

    def _collectivites_ids(self, queryset: QuerySet, name: str, ids: list) -> QuerySet:
        if not ids:
            return queryset
        if not isinstance(ids, list):
            msg = "%s should be a list."
            raise TypeError(msg, ids)
        ids.extend(
            core_models.MaterializedViewFlatMembership.objects.filter(
                group_id__in=ids,
                member_type=core_enums.TypeCollectivite.COM,
            ).values_list("member_id", flat=True)
        )
        # Include delegated town's procedures
        ids.extend(
            core_models.Commune.objects.filter(
                nouvelle_id__in=ids,
                type__in=[
                    core_enums.TypeCollectivite.COMA,
                    core_enums.TypeCollectivite.COMD,
                ],
            ).values_list("pk", flat=True)
        )
        return queryset.filter(Q(perimetre__id__in=ids)).distinct()

    def _departement(self, queryset: QuerySet, name: str, value: bool) -> QuerySet:  # noqa: FBT001
        if value is None:
            return queryset
        return queryset.filter(perimetre__departement__code_insee=value)

    def _is_parent(self, queryset: QuerySet, name: str, value: bool) -> QuerySet:  # noqa: FBT001
        if value is None:
            return queryset
        return queryset.filter(parente__isnull=value)
