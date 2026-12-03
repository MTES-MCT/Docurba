import logging

from django.db import models
from django.http import HttpRequest
from django.utils import timezone
from rest_framework import decorators, mixins, response, viewsets

from docurba.api.auth import SupabaseAuthentication
from docurba.api.permissions import IsVerified
from docurba.surveys import models as surveys_models
from docurba.www.internal_api import serializers as core_serializers
from docurba.www.internal_api import surveys_serializers

logger = logging.getLogger(__name__)


class TerritorialAuthorityValidationViewSet(
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """Résultats de l'enquête."""

    serializer_class = surveys_serializers.TerritorialSurveyValidationSerializer
    authentication_classes = [SupabaseAuthentication]  # noqa: RUF012
    permission_classes = [IsVerified]  # noqa: RUF012

    def get_queryset(self) -> models.QuerySet:
        departements = []
        if not self.request.user.profile.is_admin:
            # This will change in the future.
            departements = [self.request.user.profile.departement.code_insee]
            if self.request.user.profile.departements:
                departements.extend(self.request.user.profile.departements)
            departements = list(set(departements))
        surveys_qs = surveys_models.TerritorialAuthorityValidation.objects
        if departements:
            surveys_qs = surveys_qs.filter(
                territorial_authority__departement__code_insee__in=departements
            )

        return surveys_qs.select_related(
            "territorial_authority",
            "territorial_authority__departement",
            "territorial_authority",
            "territorial_authority__departement__region",
        )

    def perform_update(
        self,
        serializer: core_serializers.EventSerializer,
        *args,  # noqa: ANN002, ARG002
        **kwargs,  # noqa: ANN003, ARG002
    ) -> None:
        respondant = None
        responded_at = None
        if serializer.validated_data["is_validated"] is True:
            responded_at = timezone.now()
            respondant = self.request.user.profile
        serializer.validated_data["respondant"] = respondant
        serializer.validated_data["responded_at"] = responded_at
        serializer.save()

    @decorators.action(detail=False, methods=["patch"])
    def validate_bulk(self, request: HttpRequest) -> response.Response:
        ids = request.POST.getlist("ids", [])
        if ids:
            ids = [int(_id) for _id in ids if _id]
        surveys_qs = self.get_queryset().filter(pk__in=ids).order_by("pk")
        surveys_qs.update(
            is_validated=True,
            respondant=request.user.profile,
            responded_at=timezone.now(),
        )
        page = self.paginate_queryset(surveys_qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(surveys_qs, many=True)
        return response.Response(serializer.data)

    @decorators.action(detail=False, methods=["patch"])
    def unvalidate_bulk(self, request: HttpRequest) -> response.Response:
        ids = request.POST.getlist("ids", [])
        if ids:
            ids = [int(_id) for _id in ids if _id]
        surveys_qs = self.get_queryset().filter(pk__in=ids).order_by("pk")
        surveys_qs.update(
            is_validated=False,
            respondant=None,
            responded_at=None,
        )
        page = self.paginate_queryset(surveys_qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(surveys_qs, many=True)
        return response.Response(serializer.data)
