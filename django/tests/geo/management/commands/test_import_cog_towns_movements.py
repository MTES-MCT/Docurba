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
    departement_04 = core_factories.DepartementFactory(
        code_insee="04",
        nom="Hautes-Alpes",
        region=region,
    )
    departement_08 = core_factories.DepartementFactory(
        code_insee="08",
        nom="Ardennes",
        region=region,
    )
    departement_13 = core_factories.DepartementFactory(
        code_insee="13",
        nom="Bouches-du-Rhône",
        region=region,
    )
    departement_14 = core_factories.DepartementFactory(
        code_insee="14",
        nom="?",
        region=region,
    )
    departement_15 = core_factories.DepartementFactory(
        code_insee="15",
        nom="Cantal",
        region=region,
    )
    departement_50 = core_factories.DepartementFactory(
        code_insee="50",
        nom="?",
        region=region,
    )
    departement_60 = core_factories.DepartementFactory(
        code_insee="60",
        nom="Oise",
        region=region,
    )
    departement_63 = core_factories.DepartementFactory(
        code_insee="63",
        nom="Puy-de-Dôme",
        region=region,
    )
    departement_69 = core_factories.DepartementFactory(
        code_insee="69",
        nom="Rhône",
        region=region,
    )
    departement_79 = core_factories.DepartementFactory(
        code_insee="79",
        nom="Deux-Sèvres",
        region=region,
    )
    departement_80 = core_factories.DepartementFactory(
        code_insee="80",
        nom="Somme",
        region=region,
    )
    departement_971 = core_factories.DepartementFactory(
        code_insee="971",
        nom="La Guadeloupe",
        region=region,
    )
    departement_974 = core_factories.DepartementFactory(
        code_insee="974",
        nom="La Réunion",
        region=region,
    )


@pytest.mark.django_db
class TestImportCogMovements:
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
        departements: None,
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
        assert (
            first_inactive_town.ending_reason == geo_enums.ZoneEndingReason.NAME_UPDATE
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
        total_links = geo_models.ZoneThrough.objects.count()
        # total_links_all = geo_models.ZoneThrough.objects.all()
        self._call_command()
        assert total_zones == geo_models.Zone.objects.count()
        # assert total_links == geo_models.ZoneThrough.objects.count()

        # Case 5: atomicity. If an error is raised, old created objects should be rolled back.
        # Good idea but for later.

    def test_20_creation(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ) -> None:
        # Case 1: old town does not exist.
        # "10","2025-01-01","COM","63108","2","CHEIX","Cheix","Le Cheix","COM","63108","2","CHEIX SUR MORGE","Cheix-sur-Morge","Le Cheix-sur-Morge"
        self._call_command()

        # Town is created from zero. There is no old town.
        created_from_zero = geo_models.Zone.objects.get(code="97423")
        assert created_from_zero.departement.code_insee == "974"
        assert created_from_zero.type == geo_enums.ZoneType.COM
        assert created_from_zero.name == "Trois-Bassins"
        assert created_from_zero.name_with_article == "Les Trois-Bassins"
        assert created_from_zero.name_type == geo_enums.NameType.LES
        assert created_from_zero.started_at == dt.datetime(
            1946, 3, 21, 0, 0, 0, 0, tzinfo=dt.UTC
        )
        assert created_from_zero.ended_at is None
        assert created_from_zero.old_zones.count() == 0

        # Town is unmerged.
        old_town = geo_models.Zone.objects.get(
            code="15196", type="COM", started_at=geo_models.Zone.DEFAULT_STARTED_AT
        )
        assert old_town.departement.code_insee == "15"
        assert old_town.type == geo_enums.ZoneType.COM
        assert old_town.name == "Saint-Mamet-la-Salvetat"
        assert old_town.name_with_article == "Saint-Mamet-la-Salvetat"
        assert old_town.name_type == geo_enums.NameType.NO_ARTICLE_CONSONANT
        assert old_town.ended_at == dt.datetime(
            1945, 9, 16, 23, 59, 59, 999999, tzinfo=dt.UTC
        )
        assert old_town.old_zones.count() == 0
        assert old_town.ending_reason == geo_enums.ZoneEndingReason.CREATION
        assert old_town.new_zones.count() == 2

        new_town_salvetat = geo_models.Zone.objects.get(
            code="15196", type="COM", ended_at__isnull=True
        )
        assert new_town_salvetat.departement.code_insee == "15"
        assert new_town_salvetat.type == geo_enums.ZoneType.COM
        assert new_town_salvetat.name == "Saint-Mamet-la-Salvetat"
        assert new_town_salvetat.name_with_article == "Saint-Mamet-la-Salvetat"
        assert new_town_salvetat.name_type == geo_enums.NameType.NO_ARTICLE_CONSONANT
        assert new_town_salvetat.started_at == dt.datetime(
            1945, 9, 17, 0, 0, 0, 0, tzinfo=dt.UTC
        )
        assert new_town_salvetat.old_zones.count() == 1
        assert new_town_salvetat.new_zones.count() == 0
        assert new_town_salvetat.old_zones.first() == old_town

        new_town_rouget = geo_models.Zone.objects.get(
            code="15268", type="COM", ended_at__isnull=True
        )
        assert new_town_rouget.departement.code_insee == "15"
        assert new_town_rouget.type == geo_enums.ZoneType.COM
        assert new_town_rouget.name == "Rouget"
        assert new_town_rouget.name_with_article == "Le Rouget"
        assert new_town_rouget.name_type == geo_enums.NameType.LE
        assert new_town_rouget.started_at == dt.datetime(
            1945, 9, 17, 0, 0, 0, 0, tzinfo=dt.UTC
        )
        assert new_town_rouget.old_zones.count() == 1
        assert new_town_rouget.new_zones.count() == 0
        assert new_town_rouget.old_zones.first() == old_town

        # Arrondissement creation or split
        marseille = geo_models.Zone.objects.get(
            code="13055", type="COM", ended_at__isnull=True
        )
        first_arrmt = geo_models.Zone.objects.get(
            code="13201", type="ARM", ended_at__isnull=True
        )
        assert marseille.old_zones.count() == 2  # 2 arrondissements
        assert marseille.new_zones.count() == 0
        assert first_arrmt.new_zones.count() == 1
        assert first_arrmt.old_zones.count() == 0
        assert first_arrmt.new_zones.first() == marseille

        # Arrondissement split.
        lyon = geo_models.Zone.objects.get(
            code="69000", type="COM", ended_at__isnull=True
        )
        lyon_seventh_new_arrmt = geo_models.Zone.objects.get(
            code="69387", type="ARM", ended_at__isnull=True
        )
        lyon_eighteenth_arrmt = geo_models.Zone.objects.get(
            code="69388", type="ARM", ended_at__isnull=True
        )
        assert lyon.old_zones.count() == 3  # 2 arrondissements + the old one
        assert lyon.new_zones.count() == 0
        assert lyon_seventh_new_arrmt.new_zones.count() == 1
        assert lyon_seventh_new_arrmt.old_zones.count() == 1
        assert lyon_seventh_new_arrmt.new_zones.first() == lyon
        assert lyon_eighteenth_arrmt.new_zones.count() == 1
        assert lyon_eighteenth_arrmt.old_zones.count() == 1
        assert lyon_eighteenth_arrmt.new_zones.first() == lyon

    def test_30_removal(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        # Commune deleted. 2 cases.2007-02-23
        self._call_command()
        saint_barthelemy = geo_models.Zone.objects.get(
            code="97123",
            type="COM",
            ended_at=dt.datetime(2007, 2, 22, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        assert saint_barthelemy.old_zones.count() == 0
        assert saint_barthelemy.new_zones.count() == 0
        assert saint_barthelemy.ending_reason == geo_enums.ZoneEndingReason.REMOVAL

        # Commune merged into a new town.
        old_saint_martin_longueau = geo_models.Zone.objects.get(
            code="60587",
            type="COM",
            ended_at=dt.datetime(1951, 7, 8, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        new_saint_martin_longueau = geo_models.Zone.objects.get(
            code="60587",
            type="COM",
            started_at=dt.datetime(1951, 7, 9, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        sarron = geo_models.Zone.objects.get(
            code="60606",
            type="COM",
            ended_at=dt.datetime(1951, 7, 8, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        assert (
            old_saint_martin_longueau.ending_reason
            == geo_enums.ZoneEndingReason.REMOVAL
        )
        assert old_saint_martin_longueau.new_zones.count() == 1
        assert old_saint_martin_longueau.new_zones.first() == new_saint_martin_longueau
        assert sarron.ending_reason == geo_enums.ZoneEndingReason.REMOVAL
        assert sarron.new_zones.count() == 1
        assert sarron.new_zones.first() == new_saint_martin_longueau

    def test_31_simple_merge(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        self._call_command()
        # Case 1: one line.
        saint_leger_old = geo_models.Zone.objects.get(
            code="79264",
            type="COM",
            ended_at=dt.datetime(1972, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        saint_leger_new = geo_models.Zone.objects.get(
            code="79264",
            type="COM",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        assert saint_leger_old.old_zones.count() == 0
        assert saint_leger_old.new_zones.count() == 1
        assert saint_leger_old.new_zones.first() == saint_leger_new
        assert saint_leger_old.ending_reason == geo_enums.ZoneEndingReason.SIMPLE_MERGER
        assert saint_leger_new.ended_at is None

        # Case 2: multiple lines.
        mandailles_old = geo_models.Zone.objects.get(
            code="15113",
            type="COM",
            ended_at=dt.datetime(1972, 11, 30, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        mandailles_new = geo_models.Zone.objects.get(
            code="15113",
            type="COM",
            started_at=dt.datetime(1972, 12, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        saint_julien = geo_models.Zone.objects.get(
            code="15193",
            type="COM",
            ended_at=dt.datetime(1972, 11, 30, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        assert mandailles_old.old_zones.count() == 0
        assert mandailles_old.new_zones.count() == 1
        assert mandailles_old.new_zones.first() == mandailles_new
        assert mandailles_old.ending_reason == geo_enums.ZoneEndingReason.SIMPLE_MERGER
        assert mandailles_new.ended_at is None
        assert mandailles_new.old_zones.count() == 2
        assert saint_julien.new_zones.count() == 1
        assert saint_julien.new_zones.first() == mandailles_new

    def test_33_association_merger_coma(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ) -> None:
        self._call_command()

        ending_date = dt.datetime(1972, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC)
        starting_date = dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC)
        # Merged into the old Forêt-sur-Sèvre
        saint_marsault_old = geo_models.Zone.objects.get(
            code="79272", type="COM", ended_at=ending_date
        )
        saint_marsault_coma = geo_models.Zone.objects.get(
            code="79272", type="COMA", started_at=starting_date
        )
        foret_sur_sevre_old = geo_models.Zone.objects.get(
            code="79123", type="COM", ended_at=ending_date
        )
        foret_sur_sevre_new = geo_models.Zone.objects.get(
            code="79123", type="COM", started_at=starting_date
        )
        montigny_old = geo_models.Zone.objects.get(
            code="79182", type="COM", ended_at=ending_date
        )
        montigny_coma = geo_models.Zone.objects.get(
            code="79182", type="COMA", started_at=starting_date
        )

        # 2 old COMA that became a COMD and Ronde.
        assert (
            foret_sur_sevre_new.old_zones.count() == 3 + 3
        )  # RONDE is used for the 70 code.
        assert saint_marsault_coma in foret_sur_sevre_new.old_zones.all()
        assert montigny_coma in foret_sur_sevre_new.old_zones.all()
        assert foret_sur_sevre_old in foret_sur_sevre_new.old_zones.all()
        assert (
            montigny_old.ending_reason == geo_enums.ZoneEndingReason.ASSOCIATION_MERGER
        )
        assert (
            foret_sur_sevre_old.ending_reason
            == geo_enums.ZoneEndingReason.ASSOCIATION_MERGER
        )
        assert (
            saint_marsault_old.ending_reason
            == geo_enums.ZoneEndingReason.ASSOCIATION_MERGER
        )

        assert saint_marsault_coma.old_zones.count() == 1
        assert saint_marsault_coma.old_zones.first() == saint_marsault_old
        assert montigny_coma.old_zones.count() == 1
        assert montigny_coma.old_zones.first() == montigny_old

    def test_32_delegation_merger_comd(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ) -> None:
        self._call_command()
        ending_date = dt.datetime(2018, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC)
        starting_date = dt.datetime(2019, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC)

        # Case 1: Merged then unmerged.
        # The comd should be under its old com and above the new town.
        beaumont_les_nonains_old_com = geo_models.Zone.objects.get(
            code="60054",
            type="COM",
            ended_at=ending_date,
        )
        beaumont_les_nonains_comd = geo_models.Zone.objects.get(
            code="60054",
            type="COMD",
            started_at=starting_date,
        )
        neuville_garnier_old_com = geo_models.Zone.objects.get(
            code="60455",
            type="COM",
            ended_at=ending_date,
        )
        neuville_garnier_comd = geo_models.Zone.objects.get(
            code="60455",
            type="COMD",
            started_at=starting_date,
        )
        hauts_talicans = geo_models.Zone.objects.get(
            code="60054",
            type="COM",
            started_at=starting_date,
        )
        assert (
            beaumont_les_nonains_old_com.ending_reason
            == geo_enums.ZoneEndingReason.DELEGATION_MERGER
        )
        assert (
            neuville_garnier_old_com.ending_reason
            == geo_enums.ZoneEndingReason.DELEGATION_MERGER
        )
        assert beaumont_les_nonains_comd.old_zones.count() == 1
        assert (
            beaumont_les_nonains_comd.old_zones.first() == beaumont_les_nonains_old_com
        )
        assert neuville_garnier_comd.old_zones.count() == 1
        assert neuville_garnier_comd.old_zones.first() == neuville_garnier_old_com

        assert hauts_talicans.old_zones.count() == 3
        assert neuville_garnier_comd in hauts_talicans.old_zones.all()
        assert beaumont_les_nonains_comd in hauts_talicans.old_zones.all()
        assert beaumont_les_nonains_old_com in hauts_talicans.old_zones.all()

    def test_21_restoration(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ) -> None:
        self._call_command()
        # COMA restoration
        started_at = dt.datetime(1992, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC)
        ended_at = dt.datetime(1991, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC)
        saint_amand_sur_sevre_coma = geo_models.Zone.objects.get(
            code="79235",
            type="COMA",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
            ended_at=ended_at,
        )
        saint_amand_sur_sevre_new_com = geo_models.Zone.objects.get(
            code="79235",
            type="COM",
            started_at=started_at,
        )
        # # Mauléon
        mauleon_old = geo_models.Zone.objects.get(
            code="79079",
            type="COM",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
            ended_at=ended_at,
        )
        mauleon_new = geo_models.Zone.objects.get(
            code="79079",
            type="COM",
            started_at=started_at,
        )
        assert mauleon_new.old_zones.count() == 1
        assert mauleon_new.old_zones.first() == mauleon_old
        assert mauleon_old.ending_reason == geo_enums.ZoneEndingReason.RESTORATION

        assert saint_amand_sur_sevre_new_com.old_zones.count() == 2
        assert mauleon_old in saint_amand_sur_sevre_new_com.old_zones.all()
        assert (
            saint_amand_sur_sevre_coma in saint_amand_sur_sevre_new_com.old_zones.all()
        )
        assert (
            saint_amand_sur_sevre_coma.ending_reason
            == geo_enums.ZoneEndingReason.RESTORATION
        )

        # COMD restoration
        ending_date = dt.datetime(2023, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC)
        starting_date = dt.datetime(2024, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC)
        beaumont_les_nonains_comd = geo_models.Zone.objects.get(
            code="60054",
            type="COMD",
            ended_at=ending_date,
        )
        neuville_garnier_comd = geo_models.Zone.objects.get(
            code="60455",
            type="COMD",
            started_at=dt.datetime(2019, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
            ended_at__isnull=True,
        )
        hauts_talicans = geo_models.Zone.objects.get(
            code="60054",
            type="COM",
            ended_at=ending_date,
        )
        hauts_talicans_new = geo_models.Zone.objects.get(
            code="60694",
            type="COM",
            started_at=starting_date,
        )
        beaumont_les_nonains_com = geo_models.Zone.objects.get(
            code="60054",
            type="COM",
            started_at=starting_date,
        )
        assert (
            beaumont_les_nonains_comd.ending_reason
            == geo_enums.ZoneEndingReason.RESTORATION
        )
        assert hauts_talicans.ending_reason == geo_enums.ZoneEndingReason.RESTORATION

        assert neuville_garnier_comd.ended_at is None
        assert neuville_garnier_comd.new_zones.count() == 2
        assert hauts_talicans_new in neuville_garnier_comd.new_zones.all()
        assert hauts_talicans in neuville_garnier_comd.new_zones.all()

        assert hauts_talicans_new.old_zones.count() == 2
        assert neuville_garnier_comd in hauts_talicans_new.old_zones.all()
        assert hauts_talicans in hauts_talicans_new.old_zones.all()

        assert beaumont_les_nonains_com.old_zones.count() == 2
        assert hauts_talicans in beaumont_les_nonains_com.old_zones.all()
        assert beaumont_les_nonains_comd in beaumont_les_nonains_com.old_zones.all()

        # TODO: from a simple merge

    def test_34_from_comd_to_simple_merger(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        self._call_command()
        dreslincourt_coma = geo_models.Zone.objects.get(
            code="60202",
            type="COMA",
            ended_at=dt.datetime(2008, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        old_ribecourt_drelincourt = geo_models.Zone.objects.get(
            code="60537",
            type="COM",
            ended_at=dt.datetime(2008, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        new_ribecourt_drelincourt = geo_models.Zone.objects.get(
            code="60537",
            type="COM",
            started_at=dt.datetime(2009, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        assert dreslincourt_coma.new_zones.count() == 2
        assert old_ribecourt_drelincourt in dreslincourt_coma.new_zones.all()
        assert new_ribecourt_drelincourt in dreslincourt_coma.new_zones.all()

        assert new_ribecourt_drelincourt.old_zones.count() == 2
        assert old_ribecourt_drelincourt in new_ribecourt_drelincourt.old_zones.all()
        assert dreslincourt_coma in new_ribecourt_drelincourt.old_zones.all()

        assert (
            dreslincourt_coma.ending_reason
            == geo_enums.ZoneEndingReason.FROM_COMA_TO_SIMPLE_MERGER
        )
        assert (
            old_ribecourt_drelincourt.ending_reason
            == geo_enums.ZoneEndingReason.FROM_COMA_TO_SIMPLE_MERGER
        )

    def test_35_comd_removal(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        # "35","2017-01-01","COMD","60196","2","DELUGE","Déluge","Le Déluge","COM","60196","3","DRENNE","Drenne","La Drenne"
        self._call_command()

        ending_date = dt.datetime(2016, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC)
        starting_date = dt.datetime(2017, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC)
        last_comd_deluge = geo_models.Zone.objects.get(
            code="60196",
            type="COMD",
            started_at=starting_date,
            ended_at=ending_date,
        )
        new_drenne = geo_models.Zone.objects.get(
            code="60196",
            type="COM",
            started_at=starting_date,
            ended_at__isnull=True,
        )
        assert last_comd_deluge.ending_reason == geo_enums.ZoneEndingReason.COMD_REMOVAL
        assert last_comd_deluge.new_zones.count() == 1
        assert last_comd_deluge.new_zones.first() == new_drenne

    def test_41_departement_update(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        self._call_command()
        # "41","2018-01-01","COM","14513","0","PONT FARCY","Pont-Farcy","Pont-Farcy","COM","50649","0","PONT FARCY","Pont-Farcy","Pont-Farcy"

        pont_farcy_old = geo_models.Zone.objects.get(
            code="14513",
            type="COM",
            ended_at=dt.datetime(2017, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        pont_farcy_new = geo_models.Zone.objects.get(
            code="50649",
            type="COM",
            started_at=dt.datetime(2018, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        assert pont_farcy_old.new_zones.count() == 1
        assert pont_farcy_old.new_zones.first() == pont_farcy_new
        assert (
            pont_farcy_old.ending_reason
            == geo_enums.ZoneEndingReason.DEPARTEMENT_UPDATE
        )
        assert pont_farcy_old.departement.code_insee == "14"
        assert pont_farcy_new.departement.code_insee == "50"

    def test_50_county_town_update(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        self._call_command()
        # "50","1990-02-01","COMA","14697","0","TOTES","Tôtes","Tôtes","COMA","14624","0","SAINT MARTIN DE FRESNAY","Saint-Martin-de-Fresnay","Saint-Martin-de-Fresnay"

        totes_old = geo_models.Zone.objects.get(
            code="14697",
            type="COMA",
            ended_at=dt.datetime(1990, 1, 31, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        totes_new = geo_models.Zone.objects.get(
            code="14624",
            type="COMA",
            started_at=dt.datetime(1990, 2, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        assert totes_old.new_zones.count() == 1
        assert totes_old.new_zones.first() == totes_new
        assert totes_old.ending_reason == geo_enums.ZoneEndingReason.COUNTY_TOWN_UPDATE

    def test_70_coma_to_comd(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        # "70","2013-01-01","COMA","79232","3","RONDE","Ronde","La Ronde","COMD","79232","3","RONDE","Ronde","La Ronde"
        self._call_command()

        ending_date = dt.datetime(2012, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC)
        starting_date = dt.datetime(2013, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC)
        old_coma_ronde = geo_models.Zone.objects.get(
            code="79232",
            type="COMA",
            ended_at=ending_date,
        )
        ronde_new_town = geo_models.Zone.objects.get(
            code="79123",
            type="COM",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
            ended_at__isnull=True,
        )
        new_comd_ronde = geo_models.Zone.objects.get(
            code="79232",
            type="COMD",
            started_at=starting_date,
            ended_at__isnull=True,
        )
        assert old_coma_ronde.new_zones.count() == 2
        assert ronde_new_town in old_coma_ronde.new_zones.all()
        assert new_comd_ronde in old_coma_ronde.new_zones.all()

    def test_71_comd_restablishment(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        # "71","2020-04-24","COMD","8490","0","VOUZIERS","Vouziers","Vouziers","COMD","8490","0","VOUZIERS","Vouziers","Vouziers"
        self._call_command()

        ending_date = dt.datetime(2020, 4, 23, 23, 59, 59, 999999, tzinfo=dt.UTC)
        starting_date = dt.datetime(2020, 4, 24, 0, 0, 0, 0, tzinfo=dt.UTC)
        # parent_parent_town_vouziers = geo_models.Zone.objects.get(
        #     code="08490",
        #     type="COM",
        #     started_at=dt.datetime(2016, 6, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        #     ended_at=ending_date,
        # )
        parent_town_vouziers = geo_models.Zone.objects.get(
            code="08490",
            type="COM",
            ended_at__isnull=True,
        )  # ok
        old_coma_blaise = geo_models.Zone.objects.get(
            code="08068",
            type="COMA",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
            ended_at=ending_date,
        )  # ok
        new_comd_blaise = geo_models.Zone.objects.get(
            code="08068",
            type="COMD",
            started_at=starting_date,
            ended_at__isnull=True,
        )  # ok
        comd_vouziers = geo_models.Zone.objects.get(
            code="08490",
            type="COMD",
            ended_at__isnull=True,
        )  # ok
        assert new_comd_blaise.new_zones.count() == 1
        assert new_comd_blaise.new_zones.first() == parent_town_vouziers
        assert new_comd_blaise.old_zones.count() == 1
        assert new_comd_blaise.old_zones.first() == old_coma_blaise
        assert (
            old_coma_blaise.ending_reason == geo_enums.ZoneEndingReason.COMD_RESTORATION
        )

        assert parent_town_vouziers.old_zones.count() == 4
        assert comd_vouziers in parent_town_vouziers.old_zones.all()
        assert new_comd_blaise in parent_town_vouziers.old_zones.all()
        assert old_coma_blaise in parent_town_vouziers.old_zones.all()

    def test_departement_from_code_insee(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ):
        self._call_command()
        # "50","1990-02-01","COMA","14697","0","TOTES","Tôtes","Tôtes","COMA","14624","0","SAINT MARTIN DE FRESNAY","Saint-Martin-de-Fresnay","Saint-Martin-de-Fresnay"

        ventiseri_old = geo_models.Zone.objects.get(
            code="20342",
            type="COM",
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
        )
        assert ventiseri_old.departement is None
