import pytest
from django.core.management import call_command
from freezegun import freeze_time

from docurba.core import enums as core_enums
from docurba.surveys import models as surveys_models
from tests.core import factories as core_factories


@freeze_time("2025-12-01")
@pytest.mark.django_db
class TestCreateAnnualSurvey:
    def test_wet_run(self, caplog: pytest.LogCaptureFixture) -> None:
        # See CollectiviteQuerySet.that_can_hold_procedures()
        core_factories.CollectiviteFactory(type=core_enums.TypeCollectivite.COM)
        core_factories.CollectiviteFactory(type=core_enums.TypeCollectivite.CC)
        core_factories.CollectiviteFactory(
            type=core_enums.TypeCollectivite.SIVOM, competence_plan=True
        )
        core_factories.CollectiviteFactory(
            type=core_enums.TypeCollectivite.SIVOM, competence_schema=True
        )
        # Should be included
        core_factories.CollectiviteFactory(
            type=core_enums.TypeCollectivite.PETR,
            siren="200048858",
            id="200048858_PETR",
        )
        # Will be ignored
        core_factories.CollectiviteFactory(type=core_enums.TypeCollectivite.COMA)
        # Will be ignored
        core_factories.CollectiviteFactory(type=core_enums.TypeCollectivite.COMD)

        call_command("create_annual_survey", wet_run=True)

        assert caplog.messages[-1] == "Created 5 answers."
        # The ZAN survey is created automatically.
        assert surveys_models.Survey.objects.count() == 2
        survey = surveys_models.Survey.objects.last()
        assert survey.name == "Enquête annuelle 2025"
        assert survey.territorial_authorities.count() == 5

    def test_dry_run(self, caplog: pytest.LogCaptureFixture) -> None:
        core_factories.CollectiviteFactory(type=core_enums.TypeCollectivite.COM)
        core_factories.CollectiviteFactory(type=core_enums.TypeCollectivite.CC)
        core_factories.CollectiviteFactory(
            type=core_enums.TypeCollectivite.SIVOM, competence_plan=True
        )
        core_factories.CollectiviteFactory(
            type=core_enums.TypeCollectivite.SIVOM, competence_schema=True
        )
        # Should be included
        core_factories.CollectiviteFactory(
            type=core_enums.TypeCollectivite.PETR,
            siren="200048858",
            id="200048858_PETR",
        )

        # Will be ignored
        core_factories.CollectiviteFactory(type=core_enums.TypeCollectivite.COMA)
        # Will be ignored
        core_factories.CollectiviteFactory(type=core_enums.TypeCollectivite.COMD)

        call_command("create_annual_survey", wet_run=False)

        assert caplog.messages[-1] == "Created 5 answers."
        # The ZAN survey is created automatically.
        assert surveys_models.Survey.objects.count() == 2
        survey = surveys_models.Survey.objects.last()
        assert survey.name == "Enquête annuelle 2025"
        assert survey.territorial_authorities.count() == 0
