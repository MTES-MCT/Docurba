# ruff: noqa: RUF012
from rest_framework import serializers

from docurba.surveys import models as surveys_models
from docurba.www.internal_api import serializers as core_serializers


class TerritorialSurveyValidationSerializer(serializers.ModelSerializer):
    territorial_authority = core_serializers.CollectiviteSerializer(read_only=True)
    validated = serializers.BooleanField(source="is_validated")

    class Meta:
        model = surveys_models.TerritorialAuthorityValidation
        read_only_fields = [
            "id",
            "responded_at",
            "territorial_authority",
        ]
        fields = [
            *read_only_fields,
            "respondant",
            "validated",
        ]
