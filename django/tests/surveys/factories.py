import factory

from docurba.surveys import models as surveys_models


class SurveyFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = surveys_models.Survey

    name = factory.Faker("name", locale="fr_FR")


class TerritorialAuthorityValidationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = surveys_models.TerritorialAuthorityValidation

    territorial_authority = factory.SubFactory(
        "tests.core.factories.CollectiviteFactory"
    )
    survey = factory.SubFactory(SurveyFactory)
