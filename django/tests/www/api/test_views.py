import datetime as dt
import uuid
from csv import DictReader
from datetime import timedelta
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time
from pytest_django import DjangoAssertNumQueries
from syrupy import SnapshotAssertion

from docurba.core import enums as core_enums
from docurba.core import models as core_models
from docurba.www.api.views import CONCATENATED_TOPICS_AGGS
from tests.core.factories import (
    CollectiviteFactory,
    CommuneFactory,
    EventFactory,
    ProcedureFactory,
)


def csv_to_json_like(content: bytes) -> list[dict[str | Any, str | Any]]:
    return list(DictReader(content.decode().splitlines()))


@pytest.mark.parametrize("view_name", ["api:perimetres", "api:communes", "api:scots"])
@pytest.mark.django_db
class TestEveryAPI:
    @pytest.mark.parametrize(
        ("avant"),
        ["2023-1-01", "2023-02-30", "invalid-date", "2023/01/01"],
    )
    def test_invalid_avant_filter(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        view_name: str,
        avant: str,
    ) -> None:
        with django_assert_num_queries(0):
            response = client.get(reverse(view_name), {"avant": avant})

        assert response.status_code == 400
        assert (
            response.content.decode()
            == "Le paramètre 'avant' doit être une date valide au format YYYY-MM-DD."
        )


COMMUNE_BASE_NUM_QUERIES = (
    1  # core_collectivite
    + 1  # doc_frise_events
    + 1  # procedures_perimetres
)

PERIMETRE_BASE_NUM_QUERIES = (
    1  # core_collectivite
    + 1  # procedures
    + 2  # doc_frise_events
    + 2  # procedures_perimetres
)


@pytest.mark.parametrize(
    "view_name",
    ["api:perimetres", "api:communes"],
)
@pytest.mark.django_db
@freeze_time("2024-06-06")
class TestApiPerimetresAndCommunes:
    def _get_base_num_queries(self, view_name: str) -> int:
        if view_name == "api:perimetres":
            return PERIMETRE_BASE_NUM_QUERIES
        return COMMUNE_BASE_NUM_QUERIES

    def _default_procedure_factory_attrs(
        self, perimetre: list[core_models.Commune]
    ) -> dict[str, Any]:
        return {
            "for_snapshot": True,
            "with_perimetre": True,
            "with_perimetre__list": perimetre,
            "base_doc_type": core_enums.BaseDocumentType.PLU,
        }

    def test_is_intercommunal(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        view_name: str,
        snapshot: SnapshotAssertion,
    ) -> None:
        collectivite = CollectiviteFactory(for_snapshot=True)
        communes = [
            CommuneFactory(for_snapshot=True),
            CommuneFactory(
                code_insee="30135",
                nom="Jonquières-Saint-Vincent",
                departement__code_insee="30",
            ),
            CommuneFactory(
                code_insee="30189",
                nom="Nîmes",
                departement__code_insee="30",
            ),
        ]
        collectivite.adhesions.add(*communes)
        procedure = ProcedureFactory(
            **self._default_procedure_factory_attrs(perimetre=communes[1:])
            | {"base_doc_type": core_enums.BaseDocumentType.PLU, "vaut_PLH": True}
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=timezone.now(),
        )
        with django_assert_num_queries(self._get_base_num_queries(view_name)):
            response = client.get(reverse(view_name))
        assert response.status_code == 200
        assert csv_to_json_like(response.content) == snapshot()

    def test_is_not_intercommunal(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        view_name: str,
        snapshot: SnapshotAssertion,
    ) -> None:
        collectivite = CollectiviteFactory(for_snapshot=True)
        commune = CommuneFactory(for_snapshot=True)
        collectivite.adhesions.add(*[commune])
        procedure = ProcedureFactory(
            **self._default_procedure_factory_attrs(perimetre=[commune])
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=timezone.now(),
        )
        with django_assert_num_queries(self._get_base_num_queries(view_name)):
            response = client.get(reverse(view_name))
        assert response.status_code == 200
        assert csv_to_json_like(response.content) == snapshot()

    def test_is_not_plu_like(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        view_name: str,
        snapshot: SnapshotAssertion,
    ) -> None:
        collectivite = CollectiviteFactory(for_snapshot=True)
        commune = CommuneFactory(for_snapshot=True)
        collectivite.adhesions.add(*[commune])
        procedure = ProcedureFactory(
            **self._default_procedure_factory_attrs(perimetre=[commune])
            | {"base_doc_type": core_enums.BaseDocumentType.CC},
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(self._get_base_num_queries(view_name)):
            response = client.get(reverse(view_name))
        assert response.status_code == 200
        assert csv_to_json_like(response.content) == snapshot()

    @pytest.mark.parametrize(("with_filter", "expected_lines"), [(False, 2), (True, 1)])
    def test_departement_filter(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        view_name: str,
        with_filter: bool,  # noqa: FBT001
        expected_lines: int,
    ) -> None:
        commune_a = CommuneFactory(code_insee="13100")
        commune_b = CommuneFactory(code_insee="84001")
        ProcedureFactory(
            **self._default_procedure_factory_attrs(perimetre=[commune_a])
            | {"for_snapshot": False},
        )
        ProcedureFactory(
            **self._default_procedure_factory_attrs(perimetre=[commune_b])
            | {"for_snapshot": False},
        )

        filtre = {}
        if with_filter:
            filtre = {"departement": commune_a.departement.code_insee}
        with django_assert_num_queries(self._get_base_num_queries(view_name)):
            response = client.get(reverse(view_name), filtre)
        results = csv_to_json_like(response.content)
        assert len(results) == expected_lines
        if with_filter:
            assert (
                results[0][
                    "collectivite_code"
                    if view_name == "api:perimetres"
                    else "code_insee"
                ]
                == commune_a.code_insee
            )


@pytest.mark.django_db
class TestAPIPerimetres:
    BASE_NUM_QUERIES = PERIMETRE_BASE_NUM_QUERIES

    def _default_procedure_factory_params(
        self,
        perimetre: list | None = None,
        collectivite_porteuse: core_models.Collectivite | None = None,
    ) -> dict[str, Any]:
        if perimetre is None:
            perimetre = [CommuneFactory()]

        if not collectivite_porteuse:
            collectivite_porteuse = perimetre[0]

        return {
            "base_doc_type": core_enums.BaseDocumentType.PLU,
            "collectivite_porteuse": collectivite_porteuse,
            "with_perimetre": True,
            "with_perimetre__list": perimetre,
        }

    @pytest.mark.parametrize(
        "nb_communes",
        [
            pytest.param(1, id="one_commune"),
            pytest.param(2, id="several_communes"),
        ],
    )
    @pytest.mark.parametrize(
        "nb_procedures",
        [
            pytest.param(1, id="one_procedure"),
            pytest.param(2, id="several_procedures"),
        ],
    )
    def test_nominal(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        nb_communes: int,
        nb_procedures: int,
        snapshot: SnapshotAssertion,
    ) -> None:
        communes = [("30032", "Beaucaire"), ("30135", "Jonquières-Saint-Vincent")]
        for i in range(nb_communes):
            CommuneFactory(
                code_insee=communes[i][0],
                nom=communes[i][1],
                departement__code_insee="30",
            )
        procedures_uids = [
            uuid.UUID("2cd65b57-7027-4aa5-8d19-5e1baf8d6f07"),
            uuid.UUID("2cd65b57-7027-4aa5-8d19-5e1baf8d6f08"),
            uuid.UUID("2cd65b57-7027-4aa5-8d19-5e1baf8d6f09"),
            uuid.UUID("2cd65b57-7027-4aa5-8d19-5e1baf8d6f10"),
        ]
        for i in range(nb_communes):
            for ii in range(nb_procedures):
                commune = core_models.Commune.objects.get(code_insee=communes[i][0])
                ProcedureFactory(
                    pk=procedures_uids[i * nb_communes + ii],
                    collectivite_porteuse=commune,
                    base_doc_type=core_enums.BaseDocumentType.PLU,
                    with_perimetre=True,
                    with_perimetre__list=[commune],
                )

        with django_assert_num_queries(6):
            response = client.get(
                reverse("api:perimetres"),
            )

        assert response.status_code == 200
        assert csv_to_json_like(response.content) == snapshot()

    @pytest.mark.parametrize(
        ("impact", "expected_result"),
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.OPPOSABLE, "True", id="opposable"
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS, "False", id="not_opposable"
            ),
        ],
    )
    def test_column_opposable(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
        expected_result: str,
    ) -> None:
        procedure = ProcedureFactory(**self._default_procedure_factory_params())
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:perimetres"))
        results = csv_to_json_like(response.content)
        assert results[0]["opposable"] == expected_result

    def test_procedures_principales_sans_secondaires(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune = CommuneFactory()
        # Procédure principale
        principal_procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        # Procédure secondaire : belongs to a parent procedure.
        ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune],
            parente=principal_procedure,
        )
        # Archived are also ignored.
        # Archived if soft delete is true or doublon_cache_de is filled.
        ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune],
            soft_delete=True,
        )
        ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune],
            doublon_cache_de=principal_procedure,
        )

        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:perimetres"))
        results = csv_to_json_like(response.content)
        assert len(results) == 1
        assert results[0]["procedure_id"] == str(principal_procedure.pk)

    @pytest.mark.parametrize("commune_type", core_enums.TypeCollectivite.communes())
    def test_communes_types(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        snapshot: SnapshotAssertion,
        commune_type: core_enums.TypeCollectivite,
    ) -> None:
        commune = CommuneFactory(type=commune_type, for_snapshot=True)
        ProcedureFactory(
            **self._default_procedure_factory_params(perimetre=[commune]),
            for_snapshot=True,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:perimetres"))
        assert csv_to_json_like(response.content) == snapshot()

    @pytest.mark.parametrize(
        ("avant_value", "approval_date_delay", "expected_opposable_value"),
        [
            pytest.param(
                "2026-07-05",
                dt.timedelta(days=-4),
                "True",
                id="avant_is_after_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "2026-07-04",
                dt.timedelta(days=-4),
                "True",
                id="avant_is_same_as_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "2026-07-02",
                dt.timedelta(days=-4),
                "False",
                id="avant_is_before_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "",
                dt.timedelta(days=-4),
                "True",
                id="no_filter_approval_date_in_past",  # 2026-07-04
            ),
            pytest.param(
                "",
                dt.timedelta(days=12),
                "False",
                id="no_filter_approval_date_in_future",  # 2026-07-20
            ),
        ],
    )
    @freeze_time("2026-07-08")
    def test_avant_filter(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        avant_value: bool,  # noqa: FBT001
        approval_date_delay: dt.timedelta,
        expected_opposable_value: int,
    ) -> None:
        now = timezone.now()
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now + approval_date_delay,
        )
        with django_assert_num_queries(6):
            response = client.get(f"{reverse('api:perimetres')}?avant={avant_value}")
        results = csv_to_json_like(response.content)
        assert len(results) == 1
        assert results[0]["opposable"] == expected_opposable_value


@pytest.mark.django_db
class TestAPICommunes:
    BASE_NUM_QUERIES = COMMUNE_BASE_NUM_QUERIES

    def _default_procedure_factory_params(
        self,
        perimetre: list[core_models.Commune] | None = None,
        collectivite_porteuse: core_models.Collectivite | None = None,
    ) -> dict[str, Any]:
        if perimetre is None:
            perimetre = [CommuneFactory()]

        if not collectivite_porteuse:
            collectivite_porteuse = perimetre[0]

        return {
            "base_doc_type": core_enums.BaseDocumentType.PLU,
            "collectivite_porteuse": collectivite_porteuse,
            "with_perimetre": True,
            "with_perimetre__list": perimetre,
        }

    @pytest.mark.parametrize(
        ("commune_type", "is_expected_in_results"),
        [
            pytest.param(core_enums.TypeCollectivite.COMA, False, id="COMA"),
            pytest.param(core_enums.TypeCollectivite.COMD, False, id="COMD"),
            pytest.param(core_enums.TypeCollectivite.COM, True, id="COM"),
        ],
    )
    def test_communes_types(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        commune_type: core_enums.TypeCollectivite,
        is_expected_in_results: bool,  # noqa: FBT001
    ) -> None:
        perimetre = [CommuneFactory(type=commune_type)]
        ProcedureFactory(**self._default_procedure_factory_params(perimetre=perimetre))
        with django_assert_num_queries(
            self.BASE_NUM_QUERIES
            if commune_type == core_enums.TypeCollectivite.COM
            else self.BASE_NUM_QUERIES - 2
        ):
            response = client.get(reverse("api:communes"))
        assert bool(csv_to_json_like(response.content)) == is_expected_in_results

    @freeze_time("2026-07-06")
    def test_nominal(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        snapshot: SnapshotAssertion,
    ) -> None:
        now = timezone.now()
        intercommunalite = CollectiviteFactory(
            siren="243000585",
            type=core_enums.TypeCollectivite.CC,
            nom="CC Beaucaire Terre d'Argence",
            departement__code_insee="30",
        )
        commune = CommuneFactory(for_snapshot=True, intercommunalite=intercommunalite)
        collectivite_porteuse = CollectiviteFactory(
            for_snapshot=True, with_members=True, with_members__list=[commune]
        )

        ongoing_procedure = ProcedureFactory(
            **self._default_procedure_factory_params(
                perimetre=[commune],
                collectivite_porteuse=collectivite_porteuse,
            ),
            pk=uuid.UUID("1cd65b57-7027-4aa5-8d19-5e1baf8d6f09"),
        )
        EventFactory(
            procedure=ongoing_procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=now - dt.timedelta(days=62),  # 2026, 5, 5
        )
        EventFactory(
            procedure=ongoing_procedure,
            event_type__category=core_enums.EventCategory.ARRET_DE_PROJET,
            date_evenement=now - dt.timedelta(days=395),  # 2025-06-06
        )
        EventFactory(
            procedure=ongoing_procedure,
            event_type__category=core_enums.EventCategory.PORTER_A_CONNAISSANCE,
            date_evenement=now - dt.timedelta(days=364),  # 2025-07-07
        )
        EventFactory(
            procedure=ongoing_procedure,
            event_type__category=core_enums.EventCategory.PORTER_A_CONNAISSANCE_COMPLEMENTAIRE,
            date_evenement=now - dt.timedelta(days=332),  # 2025-08-08
        )
        approved_procedure = ProcedureFactory(
            pk=uuid.UUID("1cd65b57-7027-4aa5-8d19-5e1baf8d6f10"),
            **self._default_procedure_factory_params(
                perimetre=[commune],
                collectivite_porteuse=collectivite_porteuse,
            ),
        )
        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=now,  # 2026, 7, 6
        )
        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=now - dt.timedelta(days=551),  # 2025-01-01
        )
        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.PORTER_A_CONNAISSANCE,
            date_evenement=now - dt.timedelta(days=519),  # 2025-02-02
        )
        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.PORTER_A_CONNAISSANCE_COMPLEMENTAIRE,
            date_evenement=now - dt.timedelta(days=490),  # 2025-03-03
        )

        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.CARACTERE_EXECUTOIRE,
            date_evenement=now - dt.timedelta(days=458),  # 2025-04-04
        )

        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.ARRET_DE_PROJET,
            date_evenement=now - dt.timedelta(days=427),  # 2025-05-05
        )

        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        assert response["content-type"] == "text/csv;charset=utf-8"
        results = csv_to_json_like(response.content)
        assert results == snapshot()

    def test_nb_queries(
        self, client: Client, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        for _ in range(2):
            ProcedureFactory(**self._default_procedure_factory_params())
        with django_assert_num_queries(3):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200

    def test_siren_set_but_collectivite_porteuse_not_found(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        expected_commune = CommuneFactory()

        params = {
            "base_doc_type": core_enums.BaseDocumentType.PLU,
            "collectivite_porteuse_id": "123456789",
            "with_perimetre": True,
            "with_perimetre__list": [expected_commune],
        }

        procedure = ProcedureFactory(**params)
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        assert results[0]["collectivite_porteuse"] == "123456789"
        assert results[0]["cp_siren"] == "123456789"
        assert results[0]["cp_type"] == ""
        assert results[0]["cp_code_region"] == ""
        assert results[0]["cp_lib_region"] == ""
        assert results[0]["cp_code_departement"] == ""
        assert results[0]["cp_nom_departement"] == ""
        assert results[0]["cp_nom"] == ""
        assert results[0]["plan_code_etat_complet"] == ""
        assert results[0]["plan_libelle_code_etat_complet"] == ""

    def test_is_nouvelle(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune = CommuneFactory()
        ProcedureFactory(
            **self._default_procedure_factory_params(perimetre=[commune]),
        )

        commune_deleguee = CommuneFactory(
            type=core_enums.TypeCollectivite.COMD,
            nouvelle=commune,
            code_insee="30032",
            nom="Beaucaire déleguée",
            departement__code_insee="30",
        )
        ProcedureFactory(
            **self._default_procedure_factory_params(perimetre=[commune_deleguee]),
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert len(results) == 1
        assert results[0]["com_nouvelle"] == "True"

    @freeze_time("2025-02-02")
    @pytest.mark.parametrize(
        (
            "with_procedure",
            "category",
            "impact",
        ),
        [
            pytest.param(
                True,
                core_enums.EventCategory.APPROBATION,
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
            pytest.param(
                True,
                core_enums.EventCategory.PRESCRIPTION,
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(False, "", "", id="no_procedure"),
        ],
    )
    def test_commune_collectivite_porteuse(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        with_procedure: bool,  # noqa: FBT001
        category: core_enums.EventCategory,
        impact: core_enums.ProcedureStatusChoices,
        snapshot: SnapshotAssertion,
    ) -> None:
        commune = CommuneFactory(for_snapshot=True)
        collectivite = CollectiviteFactory(
            type=core_enums.TypeCollectivite.CC,
            for_snapshot=True,
        )
        if with_procedure:
            procedure = ProcedureFactory(
                **self._default_procedure_factory_params(
                    perimetre=[commune], collectivite_porteuse=collectivite
                ),
                pk=uuid.UUID("1cd65b57-7027-4aa5-8d19-5e1baf8d6f09"),
            )
            EventFactory(
                procedure=procedure,
                event_type__category=category,
                event_type__impact=impact,
                date_evenement=timezone.now(),
            )
        with django_assert_num_queries(
            self.BASE_NUM_QUERIES if with_procedure else self.BASE_NUM_QUERIES - 1
        ):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert len(results) == 1
        assert results == snapshot()

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_num_procedure_sudocuh(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
            from_sudocuh="12345",
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_num_procedure_sudocuh"] == "12345"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_num_procedure_sudocuh"] == "12345"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_nb_communes(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        perimetre = [
            CommuneFactory(code_insee="30113"),
            CommuneFactory(type=core_enums.CommuneType.COMD, code_insee="30112"),
            CommuneFactory(type=core_enums.CommuneType.COMA, code_insee="30334"),
        ]
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(
                perimetre=perimetre,
            ),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_nb_communes"] == "3"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_nb_communes"] == "3"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_moe_fields(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
            maitrise_d_oeuvre={
                "coutplanht": 10000,
                "coutplanttc": 12000,
                "nomprestaexterne": "Groupement des béliers",
            },
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_nom_sst"] == "Groupement des béliers"
            assert results[0]["pc_cout_sst_ht"] == "10000"
            assert results[0]["pc_cout_sst_ttc"] == "12000"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_nom_sst"] == "Groupement des béliers"
            assert results[0]["pa_cout_sst_ht"] == "10000"
            assert results[0]["pa_cout_sst_ttc"] == "12000"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_moe_empty_fields(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
            maitrise_d_oeuvre={
                "coutplanht": None,
                "coutplanttc": None,
                "nomprestaexterne": None,
            },
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_nom_sst"] == ""
            assert results[0]["pc_cout_sst_ht"] == ""
            assert results[0]["pc_cout_sst_ttc"] == ""
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_nom_sst"] == ""
            assert results[0]["pa_cout_sst_ht"] == ""
            assert results[0]["pa_cout_sst_ttc"] == ""

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_pluih(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        perimetre = [CommuneFactory(), CommuneFactory()]
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(perimetre=perimetre),
            vaut_PLH=True,
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_pluih"] == "True"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_pluih"] == "True"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_sectoriel(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        # We need to specify the INSEE code because results are ordered by the INSEE code
        # and we need to check the first result.
        perimetre = [
            CommuneFactory(code_insee="30135"),
            CommuneFactory(code_insee="30117"),
        ]
        collectivite_porteuse = CollectiviteFactory(
            with_members=True,
            with_members__list=[*perimetre, CommuneFactory(code_insee="30189")],
        )
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(
                perimetre=perimetre,
                collectivite_porteuse=collectivite_porteuse,
            ),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_sectoriel"] == "True"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_sectoriel"] == "True"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_not_sectoriel_one_commune(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        # We need to specify the INSEE code because results are ordered by the INSEE code
        # and we need to check the first result.
        perimetre = [
            CommuneFactory(code_insee="30135"),
        ]
        collectivite_porteuse = CollectiviteFactory(
            with_members=True,
            with_members__list=[*perimetre, CommuneFactory(code_insee="30189")],
        )
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(
                perimetre=perimetre,
                collectivite_porteuse=collectivite_porteuse,
            ),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_sectoriel"] == "False"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_sectoriel"] == "False"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_pdu_tient_lieu(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        perimetre = [CommuneFactory(), CommuneFactory()]
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(perimetre=perimetre),
            vaut_PDM=True,
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_pdu_tient_lieu"] == "True"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_pdu_tient_lieu"] == "True"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_pdu_obligatoire(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
            obligation_PDU=True,
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_pdu_obligatoire"] == "True"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_pdu_obligatoire"] == "True"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_plui_valant_scot(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: core_enums.ProcedureStatusChoices,
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
            vaut_SCoT=True,
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert results[0]["pc_plui_valant_scot"] == "True"
        elif core_enums.ProcedureStatusChoices.APPROUVE:
            assert results[0]["pa_plui_valant_scot"] == "True"

    def test_commune_sans_intercommunalite_ne_crashe_pas(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        """
        4 îles n'ont pas d'intercommunalité.

        https://fr.wikipedia.org/wiki/Catégorie:Commune_hors_intercommunalité_à_fiscalité_propre_en_France
        """
        commune = CommuneFactory(intercommunalite=None)
        ProcedureFactory(**self._default_procedure_factory_params(perimetre=[commune]))
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        assert response.status_code == 200
        results = csv_to_json_like(response.content)
        assert len(results) == 1

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    @pytest.mark.parametrize(
        ("procedure_topics", "expected_result"),
        [
            pytest.param("", "", id="no_topic"),
            pytest.param(["zan"], "Trajectoire ZAN", id="one_topic"),
            pytest.param(
                ["zan", "forest_fire"],
                "Feu de forêt,Trajectoire ZAN",
                id="several_topics",
            ),
        ],
    )
    def test_with_topics(
        self,
        impact: core_enums.ProcedureStatusChoices,
        procedure_topics: str,
        expected_result: str,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        procedure = ProcedureFactory(**self._default_procedure_factory_params())
        EventFactory(
            procedure=procedure,
            event_type__impact=impact,
        )
        if procedure_topics:
            topics = core_models.Topic.objects.filter(name__in=procedure_topics)
            procedure.topics.add(*topics)

        with django_assert_num_queries(3):
            response = client.get(reverse("api:communes"))

        results = csv_to_json_like(response.content)
        assert results[0]["pc_objets"] == (
            expected_result
            if impact == core_enums.ProcedureStatusChoices.EN_COURS
            else ""
        )
        assert results[0]["pa_objets"] == (
            expected_result
            if impact == core_enums.ProcedureStatusChoices.APPROUVE
            else ""
        )

    @freeze_time("2025-11-11")
    @pytest.mark.parametrize(
        ("category", "date_key"),
        [
            pytest.param(
                core_enums.EventCategory.PORTER_A_CONNAISSANCE_COMPLEMENTAIRE,
                "date_pac_comp",
                id="pac_complementaire",
            ),
            pytest.param(
                core_enums.EventCategory.PORTER_A_CONNAISSANCE,
                "date_pac",
                id="pac",
            ),
            pytest.param(
                core_enums.EventCategory.ARRET_DE_PROJET,
                "date_arret_projet",
                id="arret_projet",
            ),
        ],
    )
    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                id="approved_procedure",
            ),
        ],
    )
    def test_dates_pa_pc(
        self,
        category: core_enums.EventCategory,
        date_key: str,
        impact: core_enums.ProcedureStatusChoices,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        now = timezone.now()
        procedure = ProcedureFactory(**self._default_procedure_factory_params())
        EventFactory(
            event_type__impact=impact,
            date_evenement=now - dt.timedelta(days=30),  # 2025, 10, 10,
            procedure=procedure,
        )
        EventFactory(
            event_type__category=category,
            date_evenement=now,
            procedure=procedure,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = list(DictReader(response.content.decode().splitlines()))
        assert results[0][f"pc_{date_key}"] == (
            "2025-11-11" if impact == core_enums.ProcedureStatusChoices.EN_COURS else ""
        )
        assert results[0][f"pa_{date_key}"] == (
            "2025-11-11" if impact == core_enums.ProcedureStatusChoices.APPROUVE else ""
        )

    @freeze_time("2025-11-11")
    @pytest.mark.parametrize(
        ("category", "date_key"),
        [
            pytest.param(
                core_enums.EventCategory.CARACTERE_EXECUTOIRE,
                "date_executoire",
                id="executoire",
            ),
            pytest.param(
                core_enums.EventCategory.APPROBATION,
                "date_approbation",
                id="date_approbation",
            ),
        ],
    )
    def test_dates_pa_only(
        self,
        category: core_enums.EventCategory,
        date_key: str,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        now = timezone.now()
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
        )
        EventFactory(
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=now - dt.timedelta(days=30),  # 2025, 10, 10,
            procedure=procedure,
        )
        EventFactory(
            event_type__category=category,
            date_evenement=now,
            procedure=procedure,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = list(DictReader(response.content.decode().splitlines()))
        assert results[0][f"pa_{date_key}"] == "2025-11-11"

    @freeze_time("2025-11-11")
    @pytest.mark.parametrize(
        ("category", "date_key"),
        [
            pytest.param(
                core_enums.EventCategory.PRESCRIPTION,
                "date_prescription",
                id="prescription",
            ),
        ],
    )
    def test_dates_pc_only(
        self,
        category: core_enums.EventCategory,
        date_key: str,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        now = timezone.now()
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
        )
        EventFactory(
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=now - dt.timedelta(days=30),  # 2025, 10, 10,
            procedure=procedure,
        )
        EventFactory(
            event_type__category=category,
            date_evenement=now,
            procedure=procedure,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = list(DictReader(response.content.decode().splitlines()))
        assert results[0][f"pc_{date_key}"] == "2025-11-11"

    ###############################################################################
    ################################ FILTERS ######################################
    ###############################################################################
    @pytest.mark.parametrize(
        ("avant_value", "approval_date_delay", "expected_procedure_is_approved"),
        [
            pytest.param(
                "2026-07-05",
                dt.timedelta(days=-4),
                True,
                id="avant_is_after_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "2026-07-04",
                dt.timedelta(days=-4),
                True,
                id="avant_is_same_as_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "2026-07-02",
                dt.timedelta(days=-4),
                False,
                id="avant_is_before_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "", dt.timedelta(days=-4), True, id="no_filter_approval_date_in_past"
            ),  # 2026-07-04
            pytest.param(
                "",
                dt.timedelta(days=12),
                False,
                id="no_filter_approval_date_in_future",  # 2026-07-20
            ),
        ],
    )
    @freeze_time("2026-07-08")
    def test_avant_filter(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        avant_value: bool,  # noqa: FBT001
        approval_date_delay: dt.timedelta,
        expected_procedure_is_approved: int,
    ) -> None:
        procedure = ProcedureFactory(**self._default_procedure_factory_params())
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=timezone.now() - dt.timedelta(days=10),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=timezone.now() + approval_date_delay,  # 2026-07-04
        )
        with django_assert_num_queries(3):
            response = client.get(f"{reverse('api:communes')}?avant={avant_value}")
        results = csv_to_json_like(response.content)
        assert len(results) == 1
        if expected_procedure_is_approved:
            assert results[0]["pa_docurba_id"] == str(procedure.pk)
        else:
            assert results[0]["pc_docurba_id"] == str(procedure.pk)

    ###############################################################################
    ################################ Codes état ###################################
    ###############################################################################

    @pytest.mark.parametrize(
        ("with_ongoing", "with_approved"),
        [
            pytest.param(
                False,
                False,
                id="no_procedure",
            ),
            pytest.param(
                True,
                False,
                id="ongoing_procedure",
            ),
            pytest.param(
                False,
                True,
                id="approved_procedure",
            ),
            pytest.param(
                True,
                True,
                id="ongoing_and_approved",
            ),
        ],
    )
    @pytest.mark.parametrize(
        ("base_doc_type", "expected_code"),
        [
            (core_enums.BaseDocumentType.CC, "1"),
            (core_enums.BaseDocumentType.POS, "2"),
            (core_enums.BaseDocumentType.PLU, "3"),
        ],
    )
    def test_code_etat_simplifie(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        with_ongoing: bool,  # noqa: FBT001
        with_approved: bool,  # noqa: FBT001
        base_doc_type: core_enums.BaseDocumentType,
        expected_code: str,
    ) -> None:
        perimetre = [CommuneFactory()]
        if with_ongoing:
            procedure = ProcedureFactory(
                **self._default_procedure_factory_params(
                    perimetre=perimetre,
                )
                | {"base_doc_type": base_doc_type},
            )
            EventFactory(
                procedure=procedure,
                event_type__impact=core_enums.ProcedureStatusChoices.CADUC
                if base_doc_type == core_enums.BaseDocumentType.POS
                else core_enums.ProcedureStatusChoices.EN_COURS,
            )
        if with_approved:
            procedure = ProcedureFactory(
                **self._default_procedure_factory_params(
                    perimetre=perimetre,
                )
                | {"base_doc_type": base_doc_type},
            )
            EventFactory(
                procedure=procedure,
                event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            )
        with django_assert_num_queries(
            self.BASE_NUM_QUERIES
            if with_ongoing or with_approved
            else self.BASE_NUM_QUERIES - 1
        ):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        if with_approved:
            assert results[0]["plan_code_etat_simplifie"][0] == expected_code
            assert results[0]["plan_code_etat_complet"][0] == expected_code
        else:
            assert results[0]["plan_code_etat_simplifie"][0] == "9"
            assert results[0]["plan_code_etat_complet"][0] == "9"

        if with_ongoing and base_doc_type != core_enums.BaseDocumentType.POS:
            assert results[0]["plan_code_etat_simplifie"][1] == expected_code
            assert results[0]["plan_code_etat_complet"][2] == expected_code
        else:
            assert results[0]["plan_code_etat_simplifie"][1] == "9"
            assert results[0]["plan_code_etat_complet"][2] == "9"
        assert results[0]["plan_libelle_code_etat_simplifie"]
        assert results[0]["plan_libelle_code_etat_complet"]

    def test_code_etat_complet_pas_procedure(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        CommuneFactory()
        with django_assert_num_queries(self.BASE_NUM_QUERIES - 1):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert results[0]["plan_code_etat_complet"][1] == "9"
        assert results[0]["plan_code_etat_complet"][3] == "9"

    def test_code_etat_complet_competence_commune(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite_porteuse = CommuneFactory()
        perimetre = [collectivite_porteuse]
        procedure_en_cours = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse, perimetre=perimetre
            )
        )
        EventFactory(
            procedure=procedure_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        procedure_approuvee = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse,
                perimetre=perimetre,
            )
        )
        EventFactory(
            procedure=procedure_approuvee,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert results[0]["plan_code_etat_complet"][1] == "1"
        assert results[0]["plan_code_etat_complet"][3] == "1"
        assert results[0]["plan_libelle_code_etat_complet"]

    def test_code_etat_complet_interco_competence_epci(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        perimetre = [CommuneFactory(), CommuneFactory()]
        collectivite_porteuse = CollectiviteFactory()
        procedure_en_cours = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse, perimetre=perimetre
            )
        )
        EventFactory(
            procedure=procedure_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        procedure_approuvee = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse,
                perimetre=perimetre,
            )
        )
        EventFactory(
            procedure=procedure_approuvee,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert results[0]["plan_code_etat_complet"][1] == "2"
        assert results[0]["plan_code_etat_complet"][3] == "2"
        assert results[0]["plan_libelle_code_etat_complet"]

    def test_code_etat_sectoriel_competence_epci(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        perimetre = [
            CommuneFactory(code_insee="30032"),
            CommuneFactory(code_insee="30033"),
        ]
        collectivite_porteuse = CollectiviteFactory(
            with_members=True,
            with_members__list=[*perimetre, CommuneFactory(code_insee="30189")],
        )
        procedure_en_cours = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse, perimetre=perimetre
            )
        )
        EventFactory(
            procedure=procedure_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        procedure_approuvee = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse,
                perimetre=perimetre,
            )
        )
        EventFactory(
            procedure=procedure_approuvee,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert results[0]["plan_code_etat_complet"][1] == "3"
        assert results[0]["plan_code_etat_complet"][3] == "3"
        assert results[0]["plan_libelle_code_etat_complet"]

    def test_code_competence_epci(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        perimetre = [CommuneFactory()]
        collectivite_porteuse = CollectiviteFactory()
        procedure_en_cours = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse, perimetre=perimetre
            )
        )
        EventFactory(
            procedure=procedure_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        procedure_approuvee = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse,
                perimetre=perimetre,
            )
        )
        EventFactory(
            procedure=procedure_approuvee,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert results[0]["plan_code_etat_complet"][1] == "4"
        assert results[0]["plan_code_etat_complet"][3] == "4"
        assert results[0]["plan_libelle_code_etat_complet"]

    def test_code_3234(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        """
        This code does not exist in CODE_ETAT_SIMPLIFIE_TO_LIBELLE
        because the situation should not happen but it's used
        by the DGALN to spot inconsistent data.
        """  # noqa: D205
        perimetre = [CommuneFactory(code_insee="30032")]
        collectivite_porteuse = CollectiviteFactory()
        procedure_approuvee = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse,
                perimetre=[*perimetre, CommuneFactory(code_insee="30189")],
            )
        )
        EventFactory(
            procedure=procedure_approuvee,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )
        procedure_en_cours = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse, perimetre=perimetre
            )
        )
        EventFactory(
            procedure=procedure_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert results[0]["plan_code_etat_complet"] == "3234"
        assert results[0]["plan_libelle_code_etat_complet"] == ""

    def test_code_3214(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        # This code does not exist in CODE_ETAT_SIMPLIFIE_TO_LIBELLE
        # because the situation should not happen but it's used
        # by the DGALN to spot inconsistent data.
        perimetre = [CommuneFactory(code_insee="30032")]
        collectivite_porteuse = CollectiviteFactory()
        procedure_approuvee = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse,
                perimetre=[*perimetre, CommuneFactory(code_insee="30189")],
            )
        )
        EventFactory(
            procedure=procedure_approuvee,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )
        procedure_en_cours = ProcedureFactory(
            **self._default_procedure_factory_params(
                collectivite_porteuse=collectivite_porteuse, perimetre=perimetre
            )
            | {"base_doc_type": core_enums.BaseDocumentType.CC}
        )
        EventFactory(
            procedure=procedure_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES):
            response = client.get(reverse("api:communes"))
        results = csv_to_json_like(response.content)
        assert results[0]["plan_code_etat_complet"] == "3214"
        assert results[0]["plan_libelle_code_etat_complet"] == ""


@pytest.mark.django_db
class TestAPIScots:
    BASE_NUM_QUERIES = (
        1  # core_collectivite
        + 1  # procedures
        + 1  # doc_frise_events
        + 2  # procedures_perimetres
        + 1  # doc_frise_events
    )

    def _default_procedure_factory_params(
        self,
        perimetre: list | None = None,
        collectivite: core_models.Collectivite | None = None,
    ) -> dict[str, Any]:
        if perimetre is None:
            perimetre = [CommuneFactory()]
        if not collectivite:
            collectivite = CollectiviteFactory(
                with_members=True, with_members__list=perimetre
            )
        return {
            "base_doc_type": core_enums.BaseDocumentType.SCOT,
            "collectivite_porteuse": collectivite,
            "with_perimetre": True,
            "with_perimetre__list": perimetre,
        }

    @freeze_time("2026-01-01")
    def test_nominal(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        snapshot: SnapshotAssertion,
    ) -> None:
        now = timezone.now()
        collectivite_porteuse = CollectiviteFactory(
            for_snapshot=True,
            with_flat_members=True,
            with_flat_members__for_snapshot=True,
        )
        perimetre = core_models.Commune.objects.all()
        # pc_*
        ongoing_procedure = ProcedureFactory(
            **self._default_procedure_factory_params(
                perimetre=perimetre,
                collectivite=collectivite_porteuse,
            ),
            for_snapshot=True,
        )
        # pc_date_perscription
        EventFactory(
            procedure=ongoing_procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=now - dt.timedelta(days=83),  # 2025-10-10
        )
        # pc_date_publication_perimetre
        EventFactory(
            procedure=ongoing_procedure,
            event_type__category=core_enums.EventCategory.PUBLICATION_PERIMETRE,
            date_evenement=now - dt.timedelta(days=51),  # 2025-11-11
        )
        # pc_date_arret_projet
        EventFactory(
            procedure=ongoing_procedure,
            event_type__category=core_enums.EventCategory.ARRET_DE_PROJET,
            date_evenement=now - dt.timedelta(days=21),  # 2025-12-11
        )
        # pa_*
        approved_procedure = ProcedureFactory(
            **self._default_procedure_factory_params(
                perimetre=perimetre,
                collectivite=collectivite_porteuse,
            ),
            pk=uuid.UUID("1cd65b57-7027-4aa5-8d19-5e1baf8d6f10"),
        )
        # pa_date_approbation, pa_annee_approbation
        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=now,
        )
        # pa_date_prescription
        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            date_evenement=now - dt.timedelta(days=112),  # 2025-09-11
        )
        # pa_date_publication_perimetre
        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.PUBLICATION_PERIMETRE,
            date_evenement=now - dt.timedelta(days=82),  # 2025-10-11
        )

        # pa_date_arret_projet
        EventFactory(
            procedure=approved_procedure,
            event_type__category=core_enums.EventCategory.ARRET_DE_PROJET,
            date_evenement=now - dt.timedelta(days=51),  # 2025-11-11
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))
        assert csv_to_json_like(response.content) == snapshot()

    def test_nb_queries(
        self, client: Client, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        for _ in range(2):
            ProcedureFactory(**self._default_procedure_factory_params())
            with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
                response = client.get(reverse("api:scots"))
        assert response.status_code == 200

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(core_enums.ProcedureStatusChoices.APPROUVE, id="approuve"),
            pytest.param(core_enums.ProcedureStatusChoices.EN_COURS, id="en_cours"),
        ],
    )
    @pytest.mark.parametrize("nb_communes", [3, 0])
    def test_nombre_communes(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        nb_communes: int,
        impact: dict[str, core_enums.ProcedureStatusChoices],
    ) -> None:
        perimetre = CommuneFactory.create_batch(nb_communes)
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(perimetre=perimetre),
        )
        EventFactory(procedure=procedure, event_type__impact=impact)

        with django_assert_num_queries(
            self.BASE_NUM_QUERIES + 3 if nb_communes else self.BASE_NUM_QUERIES - 2
        ):
            response = client.get(reverse("api:scots"))
        result = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.APPROUVE and nb_communes != 0:
            assert result[0]["pa_nombre_communes"] == str(nb_communes)
        elif impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert result[0]["pc_nombre_communes"] == str(nb_communes)

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(core_enums.ProcedureStatusChoices.APPROUVE, id="approuve"),
            pytest.param(core_enums.ProcedureStatusChoices.EN_COURS, id="en_cours"),
        ],
    )
    def test_noserie_procedure(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: dict[str, core_enums.ProcedureStatusChoices],
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
            from_sudocuh="12345",
        )
        EventFactory(procedure=procedure, event_type__impact=impact)

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))
        result = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.APPROUVE:
            assert result[0]["pa_noserie_procedure"] == "12345"
        elif impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert result[0]["pc_noserie_procedure"] == "12345"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(core_enums.ProcedureStatusChoices.APPROUVE, id="approuve"),
            pytest.param(core_enums.ProcedureStatusChoices.EN_COURS, id="en_cours"),
        ],
    )
    def test_is_interdepartemental(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: dict[str, core_enums.ProcedureStatusChoices],
    ) -> None:
        perimetre = [
            CommuneFactory(departement__code_insee="84"),
            CommuneFactory(departement__code_insee="13"),
        ]
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(perimetre=perimetre),
        )
        EventFactory(procedure=procedure, event_type__impact=impact)

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))
        result = csv_to_json_like(response.content)
        if impact == core_enums.ProcedureStatusChoices.APPROUVE:
            assert result[0]["pa_scot_interdepartement"] == "True"
        elif impact == core_enums.ProcedureStatusChoices.EN_COURS:
            assert result[0]["pc_scot_interdepartement"] == "True"

    @pytest.mark.parametrize(
        ("impact", "expected_filled_key", "expected_empty_key"),
        [
            pytest.param(
                core_enums.ProcedureStatusChoices.EN_COURS,
                "pc_objets",
                "pa_objets",
                id="ongoing_procedure",
            ),
            pytest.param(
                core_enums.ProcedureStatusChoices.APPROUVE,
                "pa_objets",
                "pc_objets",
                id="approved_procedure",
            ),
        ],
    )
    @pytest.mark.parametrize(
        ("procedure_topics", "expected_result"),
        [
            pytest.param("", "", id="no_topic"),
            pytest.param(["zan"], "Trajectoire ZAN", id="one_topic"),
            pytest.param(
                ["zan", "forest_fire"],
                "Feu de forêt,Trajectoire ZAN",
                id="several_topics",
            ),
        ],
    )
    @pytest.mark.django_db
    def test_with_topics(
        self,
        impact: core_enums.ProcedureStatusChoices,
        expected_filled_key: str,
        expected_empty_key: str,
        procedure_topics: str,
        expected_result: str,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
        )
        EventFactory(procedure=procedure, event_type__impact=impact)
        if procedure_topics:
            topics = core_models.Topic.objects.filter(name__in=procedure_topics)
            procedure.topics.add(*topics)

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)
        assert results[0][expected_filled_key] == expected_result
        assert results[0][expected_empty_key] == ""

    @pytest.mark.parametrize("commune_type", core_enums.TypeCollectivite.communes())
    def test_communes_types(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        commune_type: core_enums.TypeCollectivite,
    ) -> None:
        perimetre = [CommuneFactory(type=commune_type)]
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(perimetre=perimetre),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))
        results = csv_to_json_like(response.content)
        assert len(results) == 1
        assert (
            results[0]["scot_codecollectivite"] == procedure.collectivite_porteuse.siren
        )

    ###############################################################################
    ################################ FILTERS ######################################
    ###############################################################################
    @pytest.mark.parametrize(("with_filter", "expected_lines"), [(False, 2), (True, 1)])
    def test_departement_filter(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        with_filter: bool,  # noqa: FBT001
        expected_lines: int,
    ) -> None:
        commune_a = CommuneFactory(departement__code_insee="13")
        commune_b = CommuneFactory(departement__code_insee="84")
        collectivite_porteuse_a = CollectiviteFactory(
            departement__code_insee="13",
            with_members=True,
            with_members__list=[commune_a],
        )
        collectivite_porteuse_b = CollectiviteFactory(
            departement__code_insee="84",
            with_members=True,
            with_members__list=[commune_b],
        )
        procedure_a = ProcedureFactory(
            collectivite_porteuse=collectivite_porteuse_a,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            with_perimetre=True,
            with_perimetre__list=[commune_a],
        )
        EventFactory(
            procedure=procedure_a,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )
        procedure_b = ProcedureFactory(
            collectivite_porteuse=collectivite_porteuse_b,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            with_perimetre=True,
            with_perimetre__list=[commune_b],
        )
        EventFactory(
            procedure=procedure_b,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )

        filtre = {}
        if with_filter:
            filtre = {"departement": collectivite_porteuse_a.departement.code_insee}
        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"), filtre)
        results = csv_to_json_like(response.content)
        assert len(results) == expected_lines
        if with_filter:
            assert results[0]["scot_codecollectivite"] == collectivite_porteuse_a.siren

    @pytest.mark.parametrize(
        ("avant_value", "approval_date_delay", "expected_procedure_is_approved"),
        [
            pytest.param(
                "2026-07-05",
                dt.timedelta(days=-4),
                True,
                id="avant_is_after_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "2026-07-04",
                dt.timedelta(days=-4),
                True,
                id="avant_is_same_as_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "2026-07-02",
                dt.timedelta(days=-4),
                False,
                id="avant_is_before_approval_date",  # 2026-07-04
            ),
            pytest.param(
                "", dt.timedelta(days=-4), True, id="no_filter_approval_date_in_past"
            ),  # 2026-07-04
            pytest.param(
                "",
                dt.timedelta(days=12),
                False,
                id="no_filter_approval_date_in_future",  # 2026-07-20
            ),
        ],
    )
    @freeze_time("2026-07-08")
    def test_avant_filter(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        avant_value: bool,  # noqa: FBT001
        approval_date_delay: dt.timedelta,
        expected_procedure_is_approved: int,
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=timezone.now() - dt.timedelta(days=10),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=timezone.now() + approval_date_delay,  # 2026-07-04
        )
        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(f"{reverse('api:scots')}?avant={avant_value}")
        results = csv_to_json_like(response.content)
        assert len(results) == 1
        if expected_procedure_is_approved:
            assert results[0]["pa_id"] == str(procedure.pk)
        else:
            assert results[0]["pc_id"] == str(procedure.pk)

    def test_retourne_que_collectivite_avec_scot(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite_avec_scot = CollectiviteFactory()

        scot_en_cours = ProcedureFactory(
            collectivite_porteuse=collectivite_avec_scot,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
        )
        EventFactory(
            procedure=scot_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )

        _collectivite_sans_procedure = CollectiviteFactory()

        collectivite_avec_plan = CollectiviteFactory()

        ProcedureFactory(
            collectivite_porteuse=collectivite_avec_plan,
            base_doc_type=core_enums.BaseDocumentType.PLU,
        )

        with django_assert_num_queries(self.BASE_NUM_QUERIES - 2):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)

        assert len(results) == 1
        assert results[0]["scot_codecollectivite"] == collectivite_avec_scot.siren
        assert results[0]["pc_id"] == str(scot_en_cours.id)

    def test_include_en_projet_publication_perimetre(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite_avec_scot = CollectiviteFactory()

        scot_en_projet = ProcedureFactory(
            collectivite_porteuse=collectivite_avec_scot,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
        )
        EventFactory(
            procedure=scot_en_projet,
            event_type__category=core_enums.EventCategory.PUBLICATION_PERIMETRE,
        )

        scot_abandonne = ProcedureFactory(
            collectivite_porteuse=collectivite_avec_scot,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
        )
        EventFactory(
            procedure=scot_abandonne,
            event_type__category=core_enums.EventCategory.PUBLICATION_PERIMETRE,
            event_type__impact=core_enums.ProcedureStatusChoices.ABANDON,
        )

        with django_assert_num_queries(self.BASE_NUM_QUERIES - 2):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)

        assert len(results) == 1
        assert results[0]["scot_codecollectivite"] == collectivite_avec_scot.siren
        assert results[0]["pc_id"] == str(scot_en_projet.id)

    def test_ignore_procedures_archivees_ou_secondaires(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite = CollectiviteFactory()

        scot_supprime = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            soft_delete=True,
        )

        _scot_doublon = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            doublon_cache_de=scot_supprime,
        )

        _scot_secondaire = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            with_parente=True,
            archived=False,
        )

        with django_assert_num_queries(1):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)

        assert len(results) == 0

    def test_retourne_collectivites_distinctes(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite_avec_scot = CollectiviteFactory()
        commune = CommuneFactory()

        scots_opposables = []
        now = timezone.now()
        for date_string in (now - timedelta(days=1), now):
            scot_opposable = ProcedureFactory(
                collectivite_porteuse=collectivite_avec_scot,
                base_doc_type=core_enums.BaseDocumentType.SCOT,
                with_perimetre=True,
                with_perimetre__list=[commune],
            )
            EventFactory(
                procedure=scot_opposable,
                event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
                date_evenement=date_string,
            )
            scots_opposables.append(scot_opposable)

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)

        assert len(results) == 1
        assert results[0]["scot_codecollectivite"] == collectivite_avec_scot.siren
        assert results[0]["pa_id"] == str(scots_opposables[1].id)

    def test_fonctionne_et_log_erreur_quand_plusieurs_scots_en_cours(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        collectivite_avec_scot = CollectiviteFactory()

        scots_en_cours = []
        for _ in range(2):
            scot_en_cours = ProcedureFactory(
                collectivite_porteuse=collectivite_avec_scot,
                base_doc_type=core_enums.BaseDocumentType.SCOT,
            )
            EventFactory(
                procedure=scot_en_cours,
                event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
                date_evenement=timezone.now(),
            )
            scots_en_cours.append(scot_en_cours)

        with django_assert_num_queries(self.BASE_NUM_QUERIES - 2):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)
        assert len(results) == 1
        assert results[0]["scot_codecollectivite"] == collectivite_avec_scot.siren
        assert results[0]["pc_id"] in [str(scot.id) for scot in scots_en_cours]

        assert (
            f"Plusieurs SCoT en cours pour la collectivité {collectivite_avec_scot.code_insee}"
            in caplog.messages
        )

    def test_retourne_scot_opposables_des_qu_une_commune_considere_opposable(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite = CollectiviteFactory()
        commune_a = CommuneFactory()
        commune_b = CommuneFactory()

        scot_opposable_a = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            type="A",
            with_perimetre=True,
            with_perimetre__list=[commune_a],
        )
        now = timezone.now()
        EventFactory(
            procedure=scot_opposable_a,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now,  # 2024-01-01
        )

        scot_precedent_a = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            type="B",
            with_perimetre=True,
            with_perimetre__list=[commune_a],
        )
        EventFactory(
            procedure=scot_precedent_a,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now - timedelta(days=25 * 365),  # 1999-01-01
        )

        scot_opposable_a_et_b = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            type="C",
            with_perimetre=True,
            with_perimetre__list=[commune_a, commune_b],
        )
        EventFactory(
            procedure=scot_opposable_a_et_b,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now - timedelta(days=365),  # 2023-01-01
        )

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)
        assert len(results) == 2
        assert results[0]["scot_codecollectivite"] == collectivite.siren
        assert results[1]["scot_codecollectivite"] == collectivite.siren
        assert sorted([results[0]["pa_id"], results[1]["pa_id"]]) == sorted(
            [str(scot_opposable_a.id), str(scot_opposable_a_et_b.id)]
        )

    def test_retourne_le_meme_scot_en_cours_pour_chaque_opposable(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        now = timezone.now()
        collectivite_avec_scot = CollectiviteFactory()
        commune_a = CommuneFactory()
        commune_b = CommuneFactory()

        scot_en_cours = ProcedureFactory(
            collectivite_porteuse=collectivite_avec_scot,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
        )
        EventFactory(
            procedure=scot_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=now,
        )

        scots_opposables = []
        for commune in [commune_a, commune_b]:
            scot_opposable = ProcedureFactory(
                collectivite_porteuse=collectivite_avec_scot,
                base_doc_type=core_enums.BaseDocumentType.SCOT,
                with_perimetre=True,
                with_perimetre__list=[commune],
            )
            EventFactory(
                procedure=scot_opposable,
                event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
                date_evenement=now,
            )
            scots_opposables.append(scot_opposable)

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)
        assert len(results) == 2
        assert results[0]["scot_codecollectivite"] == collectivite_avec_scot.siren
        assert results[0]["pc_id"] == str(scot_en_cours.id)
        assert results[1]["scot_codecollectivite"] == collectivite_avec_scot.siren
        assert results[1]["pc_id"] == str(scot_en_cours.id)
        assert sorted([results[0]["pa_id"], results[1]["pa_id"]]) == sorted(
            [str(scots_opposables[0].id), str(scots_opposables[1].id)]
        )

    @pytest.mark.parametrize(
        ("avant", "has_scot_opposable"),
        [
            (timedelta(), False),
            (timedelta(days=2), True),
            (timedelta(days=5), False),
        ],
    )
    def test_scot_caduc_est_opposable_si_interroge_avant_fin_d_echeance(
        self,
        avant: timedelta | None,
        has_scot_opposable: bool,  # noqa: FBT001
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite_avec_scot = CollectiviteFactory()
        commune = CommuneFactory()

        now = timezone.now()
        scot_opposable = ProcedureFactory(
            collectivite_porteuse=collectivite_avec_scot,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=scot_opposable,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=now - timedelta(days=4),
        )
        EventFactory(
            procedure=scot_opposable,
            event_type__impact=core_enums.ProcedureStatusChoices.CADUC,
            date_evenement=now - timedelta(days=1),
        )

        avant_param = (now.date() - avant).isoformat()
        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(f"{reverse('api:scots')}?avant={avant_param}")

        results = csv_to_json_like(response.content)
        if has_scot_opposable:
            assert len(results) == 1
            assert results[0]["scot_codecollectivite"] == collectivite_avec_scot.siren
            assert results[0]["pa_id"] == str(scot_opposable.id)
        else:
            assert len(results) == 0

    @pytest.mark.django_db
    def test_un_departement(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite_avec_scot = CollectiviteFactory()
        commune_a = CommuneFactory()
        commune_b = CommuneFactory(departement=commune_a.departement)

        scot_en_cours = ProcedureFactory(
            collectivite_porteuse=collectivite_avec_scot,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            with_perimetre=True,
            with_perimetre__list=[commune_a, commune_b],
        )
        EventFactory(
            procedure=scot_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)
        assert len(results) == 1
        assert results[0]["scot_codecollectivite"] == collectivite_avec_scot.siren
        assert results[0]["pc_id"] == str(scot_en_cours.id)
        assert not scot_en_cours.is_interdepartemental
        assert results[0]["pc_scot_interdepartement"] == "False"

    def test_plusieurs_departements(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite_avec_scot = CollectiviteFactory()
        commune_a = CommuneFactory(departement__code_insee="13")
        commune_b = CommuneFactory(departement__code_insee="84")

        scot_en_cours = ProcedureFactory(
            collectivite_porteuse=collectivite_avec_scot,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            with_perimetre=True,
            with_perimetre__list=[commune_a, commune_b],
        )
        EventFactory(
            procedure=scot_en_cours,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)
        assert len(results) == 1
        assert results[0]["scot_codecollectivite"] == collectivite_avec_scot.siren
        assert results[0]["pc_id"] == str(scot_en_cours.id)
        assert scot_en_cours.is_interdepartemental
        assert results[0]["pc_scot_interdepartement"] == "True"

    @pytest.mark.parametrize(
        "impact",
        [
            pytest.param(core_enums.ProcedureStatusChoices.APPROUVE, id="approuve"),
            pytest.param(core_enums.ProcedureStatusChoices.OPPOSABLE, id="opposable"),
        ],
    )
    def test_statut(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
        impact: dict[str, core_enums.ProcedureStatusChoices],
    ) -> None:
        procedure = ProcedureFactory(
            **self._default_procedure_factory_params(),
        )
        EventFactory(procedure=procedure, event_type__impact=impact)

        with django_assert_num_queries(self.BASE_NUM_QUERIES + 3):
            response = client.get(reverse("api:scots"))
        result = csv_to_json_like(response.content)
        assert result[0]["pa_statut"] == impact

    def test_retourne_scot_approuves_et_opposables_non_precedent(
        self,
        client: Client,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        collectivite = CollectiviteFactory()
        commune_a = CommuneFactory()

        now = timezone.now()
        scot_opposable_a = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            type="A",
            with_perimetre=True,
            with_perimetre__list=[commune_a],
        )
        EventFactory(
            procedure=scot_opposable_a,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now,
        )

        scot_precedent_a = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            type="B",
            with_perimetre=True,
            with_perimetre__list=[commune_a],
        )
        EventFactory(
            procedure=scot_precedent_a,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now - timedelta(days=25 * 365),
        )

        scot_approuve_a = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            type="AA",
            with_perimetre=True,
            with_perimetre__list=[commune_a],
        )
        EventFactory(
            procedure=scot_approuve_a,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=now - timedelta(days=25 * 365),
        )

        scot_approuve_b = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            type="AB",
            with_perimetre=True,
            with_perimetre__list=[commune_a],
        )
        EventFactory(
            procedure=scot_approuve_b,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=now,
        )

        with django_assert_num_queries(9):
            response = client.get(reverse("api:scots"))

        results = csv_to_json_like(response.content)
        assert len(results) == 3
        assert all(r["scot_codecollectivite"] == collectivite.siren for r in results)
        assert sorted(r["pa_id"] for r in results) == sorted(
            [str(scot_opposable_a.id), str(scot_approuve_a.id), str(scot_approuve_b.id)]
        )


@pytest.mark.django_db
class TestAPIUtils:
    def test_with_concatenated_topics_as_string(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        topics = core_models.Topic.objects.filter(name__in=["zan", "forest_fire"])
        procedure = ProcedureFactory()
        procedure.topics.add(*topics)
        with django_assert_num_queries(1):
            procedure = core_models.Procedure.objects.annotate(
                **CONCATENATED_TOPICS_AGGS
            ).get(pk=procedure.pk)
        assert hasattr(procedure, "concatenated_topics_as_string")
        assert procedure.concatenated_topics_as_string == "Feu de forêt,Trajectoire ZAN"
