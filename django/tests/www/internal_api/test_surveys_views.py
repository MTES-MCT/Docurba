import json

import pytest
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time
from pytest_django import DjangoAssertNumQueries
from syrupy.assertion import SnapshotAssertion

from docurba.surveys import models as surveys_models
from docurba.users import models as users_models
from tests.conftest import SupabaseApiTestClient
from tests.surveys import factories as surveys_factories
from tests.users import factories as users_factories


@pytest.fixture
def user() -> users_models.Profile:
    return users_factories.ProfileFactory(
        verified=True,
        departement__for_snapshot=True,
    )


@pytest.fixture
def validations(
    user: users_models.Profile,
) -> list[surveys_models.TerritorialAuthorityValidation]:
    return [
        surveys_factories.TerritorialAuthorityValidationFactory(
            id=1,
            territorial_authority__competence_plan=True,
            territorial_authority__departement=user.departement,
            territorial_authority__for_snapshot=True,
        ),
        surveys_factories.TerritorialAuthorityValidationFactory(
            id=2,
            territorial_authority__competence_plan=True,
            territorial_authority__departement=user.departement,
            territorial_authority__for_snapshot=True,
        ),
    ]


@pytest.mark.django_db
class TestInternalApiSurveyViews:
    BASE_QUERIES = (
        1  # profiles
        + 1  # profiles again
        + 1  # count
        + 1  # surveys_territorialauthorityvalidation
    )

    def test_list(
        self,
        user: users_models.Profile,
        validations: list[surveys_models.TerritorialAuthorityValidation],  # noqa: ARG002
        snapshot: SnapshotAssertion,
        api_client_with_auth: SupabaseApiTestClient,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        with (
            api_client_with_auth(user) as api_client,
        ):
            response = api_client.get(
                reverse("internal_api:territorial_authority_validations-list")
            )
        assert response.status_code == 200
        assert response.json()["count"] == 2
        assert response.json() == snapshot()

        # Create other validation out of scope.
        surveys_factories.TerritorialAuthorityValidationFactory(
            territorial_authority__departement__code_insee="84"
        )
        with (
            api_client_with_auth(user) as api_client,
            django_assert_num_queries(self.BASE_QUERIES),
        ):
            response = api_client.get(
                reverse("internal_api:territorial_authority_validations-list")
            )
        assert response.status_code == 200
        assert response.json()["count"] == 2

        # Not verified
        profile = users_factories.ProfileFactory(
            verified=False,
        )
        with (
            api_client_with_auth(profile) as api_client,
        ):
            response = api_client.get(
                reverse("internal_api:territorial_authority_validations-list")
            )
        assert response.status_code == 403

    def test_create(
        self,
        user: users_models.Profile,
        api_client_with_auth: SupabaseApiTestClient,
    ) -> None:
        with (
            api_client_with_auth(user) as api_client,
        ):
            response = api_client.post(
                reverse("internal_api:territorial_authority_validations-list"),
                data={"respondant": "1", "validated": True},
            )
        assert response.status_code == 405

    def test_delete(
        self,
        user: users_models.Profile,
        validations: list[surveys_models.TerritorialAuthorityValidation],
        api_client_with_auth: SupabaseApiTestClient,
    ) -> None:
        with (
            api_client_with_auth(user) as api_client,
        ):
            response = api_client.delete(
                reverse(
                    "internal_api:territorial_authority_validations-detail",
                    args=[validations[0].pk],
                ),
            )
        assert response.status_code == 405

    @freeze_time("2026-12-04")
    def test_update(
        self,
        user: users_models.Profile,
        validations: list[surveys_models.TerritorialAuthorityValidation],
        api_client_with_auth: SupabaseApiTestClient,
    ) -> None:
        data = {
            "validated": True,
            "respondant": user.pk,
        }
        validation = validations[0]
        assert validation.is_validated is False
        with (
            api_client_with_auth(user) as api_client,
        ):
            response = api_client.patch(
                reverse(
                    "internal_api:territorial_authority_validations-detail",
                    args=[validation.pk],
                ),
                data=data,
            )
        assert response.status_code == 200
        validation.refresh_from_db()
        assert validation.is_validated is True
        assert str(validation.respondant.pk) == user.pk
        assert validation.responded_at.date() == timezone.now().date()

        data = {
            "validated": False,
        }
        with (
            api_client_with_auth(user) as api_client,
        ):
            response = api_client.patch(
                reverse(
                    "internal_api:territorial_authority_validations-detail",
                    args=[validation.pk],
                ),
                data=data,
            )
        assert response.status_code == 200
        validation.refresh_from_db()
        assert validation.is_validated is False
        assert validation.respondant is None
        assert validation.responded_at is None

    def test_validate_bulk(
        self,
        user: users_models.Profile,
        validations: list[surveys_models.TerritorialAuthorityValidation],
        api_client_with_auth: SupabaseApiTestClient,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        validation = validations[0]
        assert validation.is_validated is False
        data = {
            "ids": [
                validation.pk,
            ]
        }
        data = json.dumps(data)
        with (
            api_client_with_auth(user) as api_client,
            django_assert_num_queries(self.BASE_QUERIES + 1),
        ):
            response = api_client.patch(
                reverse(
                    "internal_api:territorial_authority_validations-validate-bulk",
                ),
                data=data,
                content_type="application/json",
            )
        assert response.status_code == 200
        validation.refresh_from_db()
        assert validation.is_validated is True
        assert str(validation.respondant.pk) == user.pk
        assert validation.responded_at.date() == timezone.now().date()
        with (
            api_client_with_auth(user) as api_client,
        ):
            response = api_client.patch(
                reverse(
                    "internal_api:territorial_authority_validations-validate-bulk",
                ),
                data=json.dumps({"ids": ""}),
                content_type="application/json",
            )
        assert response.status_code == 200

    def test_unvalidate_bulk(
        self,
        user: users_models.Profile,
        validations: list[surveys_models.TerritorialAuthorityValidation],
        api_client_with_auth: SupabaseApiTestClient,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        validation = validations[0]
        validation.is_validated = True
        validation.respondant = user
        validation.responded_at = timezone.now()
        validation.save()
        data = {
            "ids": [
                validation.pk,
                validations[1].pk,
            ]
        }
        data = json.dumps(data)
        with (
            api_client_with_auth(user) as api_client,
            django_assert_num_queries(self.BASE_QUERIES + 1),
        ):
            response = api_client.patch(
                reverse(
                    "internal_api:territorial_authority_validations-unvalidate-bulk",
                ),
                data=data,
                content_type="application/json",
            )
        assert response.status_code == 200
        validation.refresh_from_db()
        assert validation.is_validated is False
        assert validation.respondant is None
        assert validation.responded_at is None

        with (
            api_client_with_auth(user) as api_client,
        ):
            response = api_client.patch(
                reverse(
                    "internal_api:territorial_authority_validations-unvalidate-bulk",
                ),
                data=json.dumps({"ids": ""}),
                content_type="application/json",
            )
        assert response.status_code == 200
