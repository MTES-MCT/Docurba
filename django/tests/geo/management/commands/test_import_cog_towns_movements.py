import csv
import datetime as dt
import uuid
from datetime import timedelta
from io import StringIO

import pytest
from django.conf import settings
from django.core.management import call_command
from django.utils import timezone
from pytest_django import DjangoAssertNumQueries

from docurba.core import enums as core_enums
from docurba.core import models as core_models
from docurba.geo import enums as geo_enums
from docurba.geo import models as geo_models
from tests.core import factories as core_factories


@pytest.fixture()
def departements():
    region = core_factories.RegionFactory(code_insee="2", nom="")
    departement_15 = core_factories.DepartementFactory(
        code_insee="15",
        nom="Cantal",
        region=region,
    )
    departement_63 = core_factories.DepartementFactory(
        code_insee="63",
        nom="Puy-de-Dôme",
        region=region,
    )
    departement_974 = core_factories.DepartementFactory(
        code_insee="974",
        nom="La Réunion",
        region=region,
    )


@pytest.mark.django_db
class TestImportCogMovements:
    # def _create_inconsistent_procedure(
    #     self, communes: list[Commune], params: dict | None = None
    # ) -> Procedure:
    #     now = timezone.now()
    #     yesterday = now - timedelta(days=1)
    #     params = {"created_at": yesterday} | params
    #     # Skip the save
    #     [procedure] = Procedure.objects.bulk_create(
    #         Procedure(
    #             base_doc_type=core_enums.BaseDocumentType.PLU,
    #             vaut_PDM=True,
    #             **params,
    #         )
    #         for _ in range(1)
    #     )
    #     # Because of some denormalized fields in CommuneProcedure,
    #     # we can't do procedure.perimetre.add(*communes)
    #     for commune in communes:
    #         CommuneProcedureFactory(procedure=procedure, commune=commune)
    #     return procedure

    def _call_command(self) -> None:
        call_command(
            "import_cog_towns_movements",
            wet_run=True,
            file_path=settings.BASE_DIR
            / "tests/geo/management/commands/fake_cog_movements.csv",
        )

    def test_10_name_has_changed(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements,
    ) -> None:

        # Case 1: old town does not exist.
        # "10","2025-01-01","COM","63108","2","CHEIX","Cheix","Le Cheix","COM","63108","2","CHEIX SUR MORGE","Cheix-sur-Morge","Le Cheix-sur-Morge"
        self._call_command()
        departement = core_models.Departement.objects.get(code_insee="63")

        # 1. The old town should be created.
        old_town = geo_models.Zone.objects.filter(
            code="63108", type="COM", ended_at__isnull=False
        )
        assert old_town.exists()
        old_town = old_town.get()
        assert old_town.code == "63108"
        assert old_town.departement == departement
        assert old_town.type == geo_enums.ZoneType.COM
        assert old_town.name == "Cheix"
        assert old_town.name_with_article == "Le Cheix"
        assert old_town.name_type == geo_enums.NameType.LE
        assert old_town.started_at == geo_models.Zone.DEFAULT_STARTED_AT
        assert old_town.ended_at == dt.datetime(
            1944, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC
        )
        assert old_town.new_zones.count() == 1
        # 3. The new town should be created.
        new_town = geo_models.Zone.objects.filter(
            code="63108", type="COM", ended_at__isnull=True
        )
        assert new_town.exists()
        new_town = new_town.get()
        assert new_town.code == "63108"
        assert new_town.departement == departement
        assert new_town.type == geo_enums.ZoneType.COM
        assert new_town.name == "Cheix-sur-Morge"
        assert new_town.name_with_article == "Le Cheix-sur-Morge"
        assert new_town.name_type == geo_enums.NameType.LE
        assert new_town.started_at == dt.datetime(1945, 1, 1, 0, 0, 0, tzinfo=dt.UTC)
        assert new_town.ended_at is None
        assert new_town.new_zones.count() == 0
        assert new_town.old_zones.count() == 1
        assert new_town.old_zones.first() == old_town

        # Case 2: several changes on the same town. The second line will modify an old zone.
        inactive_towns = geo_models.Zone.objects.filter(
            code="63109", type="COM", ended_at__isnull=False
        )
        assert inactive_towns.count() == 2
        first_inactive_town = inactive_towns.order_by("started_at").first()
        second_inactive_town = inactive_towns.order_by("started_at").last()
        active_town = geo_models.Zone.objects.get(
            code="63109", type="COM", ended_at__isnull=True
        )
        assert first_inactive_town.started_at == geo_models.Zone.DEFAULT_STARTED_AT
        assert first_inactive_town.ended_at == dt.datetime(
            1945, 1, 31, 23, 59, 59, 999999, tzinfo=dt.UTC
        )
        assert first_inactive_town.new_zones.count() == 1
        assert first_inactive_town.new_zones.first() == second_inactive_town

        assert second_inactive_town.started_at == dt.datetime(
            1945, 2, 1, 0, 0, 0, tzinfo=dt.UTC
        )
        assert second_inactive_town.ended_at == dt.datetime(
            1945, 2, 28, 23, 59, 59, 999999, tzinfo=dt.UTC
        )
        assert second_inactive_town.new_zones.count() == 1
        assert second_inactive_town.new_zones.first() == active_town

        assert active_town.started_at == dt.datetime(1945, 3, 1, 0, 0, 0, tzinfo=dt.UTC)
        assert active_town.ended_at is None
        assert active_town.new_zones.count() == 0

        # Case 3: idempotency: towns should not be created twice.
        total_zones = geo_models.Zone.objects.count()
        self._call_command()
        assert total_zones == geo_models.Zone.objects.count()

        # Case 5: atomicity. If an error is raised, old created objects should be rolled back.
        # Good idea but for later.

    def test_20_creation(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements,
    ) -> None:
        # Case 1: old town does not exist.
        # "10","2025-01-01","COM","63108","2","CHEIX","Cheix","Le Cheix","COM","63108","2","CHEIX SUR MORGE","Cheix-sur-Morge","Le Cheix-sur-Morge"
        self._call_command()
