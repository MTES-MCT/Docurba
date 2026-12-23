import datetime as dt

import pytest
from django.conf import settings
from django.core.management import call_command

from docurba.core import models as core_models
from docurba.geo import enums as geo_enums
from docurba.geo import models as geo_models
from tests.core import factories as core_factories


@pytest.fixture
def departements():
    region = core_factories.RegionFactory(code_insee="2", nom="")
    departement_1 = core_factories.DepartementFactory(
        code_insee="01",
        nom="Ain",
        region=region,
    )
    departement_2b = core_factories.DepartementFactory(
        code_insee="2B",
        nom="Haute-Corse",
        region=region,
    )
    departement_59 = core_factories.DepartementFactory(
        code_insee="59",
        nom="Nord",
        region=region,
    )
    departement_13 = core_factories.DepartementFactory(
        code_insee="13",
        nom="Bouches-du-Rhône",
        region=region,
    )


@pytest.mark.django_db
class TestImportCogTowns:
    def _call_command(self) -> None:
        call_command(
            "import_cog_referential",
            wet_run=True,
            towns_only=True,
            file_path=settings.BASE_DIR
            / "tests/geo/management/commands/fake_cog_referential.csv",
        )
        call_command(
            "import_cog_referential",
            wet_run=True,
            without_towns=True,
            file_path=settings.BASE_DIR
            / "tests/geo/management/commands/fake_cog_referential.csv",
        )

    def test_import_towns(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ) -> None:
        self._call_command()
        # simple zone
        abergement = geo_models.Zone.objects.get(
            code="01002",
            type="COM",
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
            ended_at__isnull=True,
        )
        assert abergement.departement.code_insee == "01"
        assert abergement.name == "Abergement-de-Varey"
        assert abergement.name_with_article == "L'Abergement-de-Varey"
        assert abergement.name_type == geo_enums.NameType.L
        assert abergement.old_zones.count() == 0
        assert abergement.new_zones.count() == 0

        # a COMD exists with the same code.
        arboys = geo_models.Zone.objects.get(
            code="01015",
            type="COM",
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
            ended_at__isnull=True,
        )
        assert arboys.departement.code_insee == "01"
        assert arboys.name == "Arboys en Bugey"
        assert arboys.name_with_article == "Arboys en Bugey"
        assert arboys.name_type == geo_enums.NameType.NO_ARTICLE_VOWEL
        assert arboys.old_zones.count() == 1  # The COMD
        assert arboys.new_zones.count() == 0

        # 2B
        aghione = geo_models.Zone.objects.get(
            code="2B002",
            type="COM",
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
            ended_at__isnull=True,
        )
        assert aghione.departement.code_insee == "2B"
        assert aghione.name == "Aghione"
        assert aghione.name_with_article == "Aghione"
        assert aghione.name_type == geo_enums.NameType.NO_ARTICLE_VOWEL
        assert aghione.old_zones.count() == 0
        assert aghione.new_zones.count() == 0

    def test_import_comd_coma_arm(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        self._call_command()
        arbignieu_comd = geo_models.Zone.objects.get(
            code="01015",
            type="COMD",
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
            ended_at__isnull=True,
        )
        arboys = geo_models.Zone.objects.get(
            code="01015",
            type="COM",
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
            ended_at__isnull=True,
        )
        assert arbignieu_comd.new_zones.count() == 1
        assert arbignieu_comd.new_zones.first() == arboys

        # COMA and parent is in another departement.
        marseille_arm_1 = geo_models.Zone.objects.get(
            code="13201",
            type="ARM",
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
            ended_at__isnull=True,
        )
        marseille = geo_models.Zone.objects.get(
            code="13055",
            type="COM",
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
            ended_at__isnull=True,
        )
        assert marseille_arm_1.new_zones.count() == 1
        assert marseille_arm_1.new_zones.first() == marseille
        assert marseille_arm_1.departement.code_insee == "13"
