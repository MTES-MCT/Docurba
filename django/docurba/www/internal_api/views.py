import logging
from urllib.request import Request

import supabase_auth.errors as supabase_errors
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import models
from rest_framework import generics, status, viewsets
from rest_framework.response import Response
from sendgrid_backend.mail import HTTPError

from docurba.api.auth import SupabaseAuthentication
from docurba.api.permissions import IsVerified
from docurba.core import enums as core_enums
from docurba.core import models as core_models
from docurba.users import models as users_models
from docurba.utils.api.views import PublicAPIView
from docurba.www.internal_api import filters as custom_filters
from docurba.www.internal_api import serializers as core_serializers

logger = logging.getLogger(__name__)


class CollectiviteViewSet(PublicAPIView, viewsets.ReadOnlyModelViewSet):
    """Collectivités en base."""

    serializer_class = core_serializers.CollectiviteSerializer
    filterset_class = custom_filters.CollectiviteFilter
    lookup_field = "code_insee_unique"

    def get_serializer_context(self) -> dict:
        context = super().get_serializer_context()
        if "avec_membres_niveaux_inferieurs" in self.request.query_params:
            context["with_flat_members"] = True

        if "avec_groupements_niveaux_superieurs" in self.request.query_params:
            context["with_flat_groups"] = True

        if "avec_groupements" in self.request.query_params:
            context["with_groups"] = True

        if "avec_membres" in self.request.query_params:
            context["with_members"] = True

        return context

    def get_queryset(self):  # noqa: ANN201
        qs = core_models.Collectivite.objects.select_related(
            "departement", "departement__region", "commune__intercommunalite"
        ).order_by("siren", "code_insee")
        if "with_flat_members" in self.get_serializer_context():
            qs = qs.prefetch_related(
                models.Prefetch(
                    "flat_members",
                    queryset=qs,
                )
            )
        if "with_flat_groups" in self.get_serializer_context():
            qs = qs.prefetch_related(
                models.Prefetch(
                    "flat_groups",
                    queryset=qs,
                )
            )
        if "with_groups" in self.get_serializer_context():
            qs = qs.prefetch_related(
                models.Prefetch(
                    "adhesions",
                    queryset=qs,
                )
            )
        if "with_members" in self.get_serializer_context():
            qs = qs.prefetch_related(
                models.Prefetch(
                    "collectivites_adherentes",
                    queryset=qs,
                )
            )
        return qs.all()


class CommuneViewSet(PublicAPIView, viewsets.ReadOnlyModelViewSet):
    """Communes en base."""

    queryset = (
        core_models.Commune.objects.select_related(
            "departement",
            "departement__region",
            "intercommunalite",
        )
        .order_by("code_insee")
        .all()
    )
    serializer_class = core_serializers.CommuneSerializer
    filterset_class = custom_filters.CommuneFilter


# NOTE(cms): this should not be public. Make it private.
class EventTypeViewSet(PublicAPIView, viewsets.ReadOnlyModelViewSet):
    queryset = core_models.EventType.active_objects.all()
    serializer_class = core_serializers.EventTypeSerializer
    filterset_class = custom_filters.EventTypeFilter


class PublicEventViewSet(PublicAPIView, viewsets.ReadOnlyModelViewSet):
    """Vue publique des évenements en base."""

    queryset = core_models.Event.full_objects.exclude_archived().filter_public()
    serializer_class = core_serializers.PublicEventSerializer
    filterset_class = custom_filters.EventFilter


class EventViewSet(viewsets.ModelViewSet):
    """Evenements en base."""

    serializer_class = core_serializers.EventSerializer
    filterset_class = custom_filters.EventFilter
    authentication_classes = [SupabaseAuthentication]  # noqa: RUF012
    permission_classes = [IsVerified]  # noqa: RUF012

    def get_queryset(self):  # noqa: ANN201
        events_qs = core_models.Event.full_objects.exclude_archived().select_related(
            "event_type", "profile"
        )
        if not self.request.user.profile.is_admin:
            # Same user access control as ProcedureViewSet.get_queryset:
            # only expose events attached to a procedure whose perimetre
            # contains at least one commune from the user's departements.
            departements = [self.request.user.profile.departement.code_insee]
            if self.request.user.profile.departements:
                departements.extend(self.request.user.profile.departements)
            departements = list(set(departements))
            events_qs = events_qs.filter(
                models.Exists(
                    core_models.CommuneProcedure.objects.filter(
                        procedure=models.OuterRef("procedure"),
                        commune__departement__code_insee__in=departements,
                    )
                )
            )
        return events_qs

    def perform_destroy(self, instance: core_models.Event) -> None:
        instance.archive(archived_by=self.request.user.profile)
        instance.save()
        self._synchronize_status(instance.procedure)

    def perform_create(self, serializer: core_serializers.EventSerializer) -> None:
        serializer.save(
            profile=self.request.user.profile, created_by=self.request.user.profile
        )
        self._synchronize_status(serializer.validated_data["procedure"])

    def perform_update(self, serializer: core_serializers.EventSerializer) -> None:
        serializer.save(profile=self.request.user.profile)
        self._synchronize_status(serializer.instance.procedure)

    def _synchronize_status(self, procedure: core_models.Procedure) -> None:
        # See Procedure.compute_status
        models.prefetch_related_objects(
            [procedure],
            models.Prefetch(
                "event_set",
                queryset=core_models.Event.objects.filter_impactful(
                    date_pivot=procedure.date_pivot
                ),
            ),
        )
        old_status = procedure.status
        new_status = procedure.compute_status()
        if new_status == old_status:
            return

        procedure.status = new_status
        procedure.save(update_fields=["status"], update_denormalized_fields=False)

        if core_enums.ProcedureStatusChoices.OPPOSABLE in [old_status, new_status]:
            self._sync_commune_procedure_opposability(procedure)

    def _sync_commune_procedure_opposability(
        self, procedure: core_models.Procedure
    ) -> None:
        # Update the opposable flag on every perimetre line of this
        # procedure's communes, following the commune-level view of
        # opposability.
        communes = (
            core_models.Commune.objects.filter(procedures_through__procedure=procedure)
            .distinct()
            .prefetch_related(
                models.Prefetch(
                    "procedures_through__procedure",
                    queryset=core_models.Procedure.objects.with_date_pivot(
                        procedure.date_pivot
                    ),
                ),
                models.Prefetch(
                    "procedures_through__procedure__event_set",
                    queryset=core_models.Event.objects.filter_impactful(
                        date_pivot=procedure.date_pivot
                    ),
                ),
            )
        )

        perimetre_lines_to_update = []
        for commune in communes:
            opposable_line_ids = {
                line.id
                for line in core_models.CommuneProcedure.get_opposables_for_commune(
                    commune
                )
            }
            for perimetre_line in commune.procedures_through.all():
                opposable = perimetre_line.id in opposable_line_ids
                if perimetre_line.opposable == opposable:
                    continue
                perimetre_line.opposable = opposable
                perimetre_lines_to_update.append(perimetre_line)

        if perimetre_lines_to_update:
            core_models.CommuneProcedure.objects.bulk_update(
                perimetre_lines_to_update, ["opposable"], batch_size=1000
            )


class UserMustUpdatePasswordView(PublicAPIView, generics.GenericAPIView):
    def get(self, request: Request, *args, **kwargs) -> Response:  # noqa: ANN002, ANN003, ARG002
        must_update_password = (
            "email" in request.GET
            and users_models.Profile.objects.filter(
                email=request.GET.get("email"), must_update_password=True
            ).exists()
        )
        return Response({"must_update_password": must_update_password})


class UserPassword(generics.GenericAPIView):
    def post(self, request: Request, *args, **kwargs) -> Response:  # noqa: ANN002, ANN003, ARG002
        if "password" not in request.data:
            return Response(
                {"errors": ["Il n'y a pas de mot de passe."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        password = request.data.get("password")
        try:
            validate_password(password=password)
        except ValidationError as errors:
            return Response(
                {"errors": list(errors)}, status=status.HTTP_400_BAD_REQUEST
            )

        try:
            request.user.supabase_client.auth.update_user({"password": password})
        except (
            supabase_errors.AuthApiError,
            supabase_errors.AuthError,
            supabase_errors.AuthSessionMissingError,
            supabase_errors.AuthUnknownError,
            supabase_errors.AuthWeakPasswordError,
        ):
            logger.exception("Supabase error")
            return Response(
                {"errors": ["Merci d'essayer un autre mot de passe."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        profile = request.user.profile
        if profile and profile.must_update_password:
            profile.must_update_password = False
            profile.save()

        if profile:
            try:
                profile.update_password_email().send()
            except HTTPError:
                logger.exception("Sendgrid error")

        return Response(
            {"message": "Mot de passe mis à jour."}, status=status.HTTP_201_CREATED
        )


class ProcedureViewSet(viewsets.ModelViewSet):
    authentication_classes = [SupabaseAuthentication]  # noqa: RUF012
    permission_classes = [IsVerified]  # noqa: RUF012
    serializer_class = core_serializers.ProcedureSerializer
    filterset_class = custom_filters.ProcedureFilter

    def get_queryset(self):  # noqa: ANN201
        procedures_qs = core_models.Procedure.objects.exclude_archived()
        if not self.request.user.profile.is_admin:
            # This will change in the future.
            departements = [self.request.user.profile.departement.code_insee]
            if self.request.user.profile.departements:
                departements.extend(self.request.user.profile.departements)
            departements = list(set(departements))
            procedures_qs = procedures_qs.filter(
                models.Exists(
                    core_models.CommuneProcedure.objects.filter(
                        procedure=models.OuterRef("pk"),
                        commune__departement__code_insee__in=departements,
                    )
                )
            )
        return (
            procedures_qs.defer(None)
            .with_collectivite_porteuse_communes_adherentes_count()
            .with_perimetre_without_deleguees_count()
            .select_related(
                "collectivite_porteuse",
                "collectivite_porteuse__commune",
            )
            .prefetch_related(
                models.Prefetch(
                    "topics_through",
                    core_models.ProcedureTopic.objects.select_related("topic"),
                ),
                models.Prefetch(
                    "perimetre",
                    core_models.Commune.objects.select_related(
                        "departement",
                        "departement__region",
                        "intercommunalite",
                    )
                    .with_opposable()
                    .order_by("code_insee"),
                ),
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.exclude_archived()
                    .exclude(date_evenement=None)
                    .select_related("event_type"),
                ),
            )
            .order_by("pk")
        )

    def update(self) -> Response:
        return NotImplementedError

    def destroy(self) -> Response:
        return NotImplementedError


class PublicProcedureViewSet(PublicAPIView, viewsets.ReadOnlyModelViewSet):
    """Vue publique des procédures en base."""

    serializer_class = core_serializers.PublicProcedureSerializer
    filterset_class = custom_filters.ProcedureFilter

    def get_queryset(self):  # noqa: ANN201
        return (
            core_models.Procedure.objects.exclude_archived()
            .defer(None)
            .with_collectivite_porteuse_communes_adherentes_count()
            .with_perimetre_without_deleguees_count()
            .select_related(
                "collectivite_porteuse",
                "collectivite_porteuse__commune",
            )
            .prefetch_related(
                models.Prefetch(
                    "topics_through",
                    core_models.ProcedureTopic.objects.select_related("topic"),
                ),
                models.Prefetch(
                    "perimetre",
                    core_models.Commune.objects.select_related(
                        "departement",
                        "departement__region",
                        "intercommunalite",
                    )
                    .with_opposable()
                    .order_by("code_insee"),
                ),
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.exclude_archived()
                    .filter_public()
                    .exclude(date_evenement=None)
                    .select_related("event_type"),
                ),
            )
            .order_by("pk")
        )


class ProcedureComputeName(PublicAPIView, generics.GenericAPIView):
    def get(self, request: Request, *args, **kwargs) -> Response:  # noqa: ANN002, ANN003, ARG002
        serializer = core_serializers.ProcedureNameSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = serializer.data
        return Response(
            {
                "name": data["name"],
                "shortName": data["shortName"],
                "shortNameWithZoneName": data["shortNameWithZoneName"],
            },
            status=status.HTTP_200_OK,
        )
