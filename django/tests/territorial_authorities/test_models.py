import pytest
from django.core.exceptions import ValidationError

from docurba.territorial_authorities import enums as authorities_enums
from docurba.territorial_authorities import models as authorities_models


@pytest.mark.django_db
class TestIntermunicipalityModel:
    def test_save(self):
        # TODO: create factory
        intermunicipality = authorities_models.Intermunicipality.objects.create(
            type=authorities_enums.TerritorialAuthorityType.CC,
            siren="123456789",
        )
        assert (
            intermunicipality.category
            == authorities_enums.TerritorialAuthorityCategory.INTERMUNICIPALITY
        )
        municipality = authorities_models.Municipality.objects.create(
            type=authorities_enums.TerritorialAuthorityType.COM,
            insee_code="12345",
            siren="123456789",
        )
        assert (
            municipality.category
            == authorities_enums.TerritorialAuthorityCategory.MUNICIPALITY
        )
        with pytest.raises(ValidationError):
            authorities_models.Intermunicipality.objects.create(
                category=authorities_enums.TerritorialAuthorityCategory.INTERMUNICIPALITY,
                type=authorities_enums.TerritorialAuthorityType.CC,
                insee_code="12345",
            )

        with pytest.raises(ValidationError):
            authorities_models.Intermunicipality.objects.create(
                category=authorities_enums.TerritorialAuthorityCategory.INTERMUNICIPALITY,
                type=authorities_enums.TerritorialAuthorityType.CC,
                intermunicipality=intermunicipality,
            )
