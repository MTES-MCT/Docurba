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
        nom="?",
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
        self._call_command()
        assert total_zones == geo_models.Zone.objects.count()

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

        # 79277
        # Case 1: Before is the same as after
        # Close the old one and create a new one, even if there is no change.
        # Ending reason: 33.
        saint_martin_de_sanzay_new = geo_models.Zone.objects.get(
            code="79277", type="COM", ended_at__isnull=True
        )
        saint_martin_de_sanzay_old = geo_models.Zone.objects.get(
            code="79277", type="COM", ended_at__isnull=False
        )
        assert (
            saint_martin_de_sanzay_old.ending_reason
            == geo_enums.ZoneEndingReason.ASSOCIATION_MERGER
        )
        assert saint_martin_de_sanzay_new.old_zones.count() == 1
        assert (
            saint_martin_de_sanzay_new.old_zones.first() == saint_martin_de_sanzay_old
        )

        # 79235
        # Case 2: before: COM, after: COMA.
        # Find the other line where code before is the COMA. code after is the new town.
        # => Create the COMA (classic new line creation).
        # COMD old zone = her old COM.
        # new town old_zones should contain the COMA.
        # This COMA is restablished in 1992.
        saint_amand_sur_sevre_coma = geo_models.Zone.objects.get(
            code="79235",
            type="COMA",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        saint_amand_sur_sevre_com = geo_models.Zone.objects.get(
            code="79235",
            type="COM",
            ended_at=dt.datetime(1972, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        saint_amand_sur_sevre_new_town = geo_models.Zone.objects.get(
            code="79079",
            type="COM",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        assert (
            saint_amand_sur_sevre_com.ending_reason
            == geo_enums.ZoneEndingReason.ASSOCIATION_MERGER
        )
        assert saint_amand_sur_sevre_com.old_zones.count() == 0
        assert saint_amand_sur_sevre_com.new_zones.count() == 1
        assert saint_amand_sur_sevre_com.new_zones.first() == saint_amand_sur_sevre_coma
        # It's restablished later on. See test_21_restoration.
        assert saint_amand_sur_sevre_coma.new_zones.count() == 2
        assert (
            saint_amand_sur_sevre_new_town in saint_amand_sur_sevre_coma.new_zones.all()
        )
        # It's restablished later on. See test_21_restoration.
        assert saint_amand_sur_sevre_new_town.new_zones.count() == 1

        # # 80557
        # # Case 3: before: COM, after: COM (but different code).
        # # => merged into the new town.
        mons_en_chaussee_new = geo_models.Zone.objects.get(
            code="80557", type="COM", ended_at__isnull=True
        )
        mons_en_chaussee_old = geo_models.Zone.objects.get(
            code="80557", type="COM", ended_at__isnull=False
        )
        assert (
            mons_en_chaussee_old.ending_reason
            == geo_enums.ZoneEndingReason.ASSOCIATION_MERGER
        )
        assert mons_en_chaussee_new.old_zones.count() == 1
        assert mons_en_chaussee_new.old_zones.first() == mons_en_chaussee_old

    def test_32_delegation_merger_comd(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ) -> None:
        self._call_command()

        # Case 1: Merged then unmerged.
        # The comd should be under its old com and above the new town.
        beaumont_les_nonains_com = geo_models.Zone.objects.get(
            code="60054",
            type="COM",
            ended_at=dt.datetime(2018, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC),
        )
        beaumont_les_nonains_comd = geo_models.Zone.objects.get(
            code="60054",
            type="COMD",
            started_at=dt.datetime(2019, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        neuville_garnier_comd = geo_models.Zone.objects.get(
            code="60455",
            type="COMD",
            started_at=dt.datetime(2019, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        hauts_talicans = geo_models.Zone.objects.get(
            code="60054",
            type="COM",
            started_at=dt.datetime(2019, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        assert (
            beaumont_les_nonains_com.ending_reason
            == geo_enums.ZoneEndingReason.DELEGATION_MERGER
        )
        assert beaumont_les_nonains_comd.old_zones.count() == 1
        assert beaumont_les_nonains_comd.new_zones.count() == 1
        assert beaumont_les_nonains_comd.new_zones.first() == hauts_talicans
        assert neuville_garnier_comd.new_zones.count() == 1
        assert hauts_talicans in neuville_garnier_comd.new_zones.all()

    def test_21_restoration(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
        departements: None,
    ) -> None:
        self._call_command()
        # "21","1992-01-01","COM","79079","0","MAULEON","Mauléon","Mauléon","COM","79079","0","MAULEON","Mauléon","Mauléon"
        # "21","1992-01-01","COM","79079","0","MAULEON","Mauléon","Mauléon","COM","79235","0","SAINT AMAND SUR SEVRE","Saint-Amand-sur-Sèvre","Saint-Amand-sur-Sèvre"
        # "21","1992-01-01","COMA","79235","0","SAINT AMAND SUR SEVRE", "Saint-Amand-sur-Sèvre","Saint-Amand-sur-Sèvre","COM","79235","0","SAINT AMAND SUR SEVRE","Saint-Amand-sur-Sèvre","Saint-Amand-sur-Sèvre"
        saint_amand_sur_sevre_coma = geo_models.Zone.objects.get(
            code="79235",
            type="COMA",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        saint_amand_sur_sevre_new_com = geo_models.Zone.objects.get(
            code="79235",
            type="COM",
            started_at=dt.datetime(1992, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        # Mauléon
        mauleon_old = geo_models.Zone.objects.get(
            code="79079",
            type="COM",
            started_at=dt.datetime(1973, 1, 1, 0, 0, 0, 0, tzinfo=dt.UTC),
        )
        mauleon_new = geo_models.Zone.objects.get(
            code="79079",
            type="COM",
            started_at=dt.datetime(1992, 1, 1, 0, 0, tzinfo=dt.UTC),
        )
        assert saint_amand_sur_sevre_coma.new_zones.count() == 2
        assert (
            saint_amand_sur_sevre_new_com in saint_amand_sur_sevre_coma.new_zones.all()
        )

        assert (
            saint_amand_sur_sevre_coma.ending_reason
            == geo_enums.ZoneEndingReason.RESTORATION
        )
        assert mauleon_old.ending_reason == geo_enums.ZoneEndingReason.RESTORATION
        # assert it is still in the old new com zones.
        assert mauleon_old.new_zones.count() == 1
        assert mauleon_old.new_zones.first() == mauleon_new
        assert mauleon_old.old_zones.count() == 1
        assert mauleon_old.old_zones.first() == saint_amand_sur_sevre_coma

        # TODO: test COMD restoration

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
        raise
        # TODO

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
