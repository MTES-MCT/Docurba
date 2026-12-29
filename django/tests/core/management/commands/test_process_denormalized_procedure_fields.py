import csv
import uuid
from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone
from pytest_django import DjangoAssertNumQueries

from docurba.core import enums as core_enums
from docurba.core.models import Commune, Procedure
from tests.core.factories import (
    CollectiviteFactory,
    CommuneFactory,
    CommuneProcedureFactory,
    EventFactory,
    ProcedureFactory,
)


@pytest.mark.django_db
class TestProcessDenormalizedProcedureFields:
    def _create_inconsistent_procedure(
        self, communes: list[Commune], params: dict | None = None
    ) -> Procedure:
        now = timezone.now()
        yesterday = now - timedelta(days=1)
        params = {"created_at": yesterday} | params
        procedure = ProcedureFactory.build(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PDM=True,
            project=None,
            status=core_enums.ProcedureStatusChoices.ABANDON,
            last_impactful_event_date="1234-01-01T02:00:00+02:00",
            **params,
        )
        procedure.save(update_denormalized_fields=False)
        # Because of some denormalized fields in CommuneProcedure,
        # we can't do procedure.perimetre.add(*communes)
        for commune in communes:
            CommuneProcedureFactory(procedure=procedure, commune=commune)
        return procedure

    def test_call_command__no_procedure(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
    ) -> None:
        ProcedureFactory(base_doc_type=core_enums.BaseDocumentType.PLU, vaut_PDM=True)

        call_command("process_denormalized_procedure_fields")
        output = capsys.readouterr()

        # No procedure to update
        expected_csv = "procedure_id;dynamic_doc_type;doc_type;dynamic_departements;departements;dynamic_name;name;dynamic_status;status;dynamic_last_impactful_event_date;last_impactful_event_date\n"
        assert expected_csv == output.out
        assert caplog.messages[-1] == "0 inconsistent procedures"

    def test_call_command__inconsistent_procedures(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
    ) -> None:
        communes = [
            CommuneFactory(code_insee="30188", code_insee_unique="30188"),
            CommuneFactory(code_insee="30189", code_insee_unique="30189"),
        ]
        self._create_inconsistent_procedure(
            communes=communes,
            params={"id": uuid.UUID("fb48c069-33c6-4ed2-9db3-054e99ea7981")},
        )

        expected_csv = {
            "procedure_id": "fb48c069-33c6-4ed2-9db3-054e99ea7981",
            "dynamic_doc_type": "PLUiM",
            "doc_type": "PLU",
            "dynamic_departements": "['30']",
            "departements": "",
            "dynamic_name": "Élaboration 1 PLUiM",
            "name": "",
            "dynamic_status": str(core_enums.ProcedureStatusChoices.EN_PROJET),
            "status": "abandon",
            "dynamic_last_impactful_event_date": "",
            "last_impactful_event_date": "1234-01-01 00:00:00+00:00",
        }

        # Check by default.
        call_command("process_denormalized_procedure_fields")
        output = capsys.readouterr()

        reader = csv.DictReader(StringIO(output.out), delimiter=";")
        first_line = next(reader)
        assert reader.line_num == 2
        assert first_line == expected_csv

        procedure = Procedure.objects.get(pk="fb48c069-33c6-4ed2-9db3-054e99ea7981")
        assert procedure.doc_type != procedure.dynamic_doc_type

        assert caplog.messages[-1] == "1 inconsistent procedures"

        # Update mode
        call_command("process_denormalized_procedure_fields", mode="update")
        output = capsys.readouterr()

        reader = csv.DictReader(StringIO(output.out), delimiter=";")
        first_line = next(reader)
        assert reader.line_num == 2
        assert first_line == expected_csv
        assert caplog.messages[-1] == "1 inconsistent procedures"

        procedure = Procedure.objects.get(pk="fb48c069-33c6-4ed2-9db3-054e99ea7981")
        assert procedure.doc_type == procedure.dynamic_doc_type

    def test_assert_num_queries(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        collectivite_porteuse = CollectiviteFactory()
        Procedure.objects.bulk_create(
            Procedure(
                id=uid,
                base_doc_type=core_enums.BaseDocumentType.PLU,
                vaut_PDM=True,
                created_at=timezone.now() - timedelta(days=1),
                collectivite_porteuse=collectivite_porteuse,
            )
            for uid in [
                uuid.UUID("fb48c069-33c6-4ed2-9db3-054e99ea7981"),
                uuid.UUID("fb48c069-33c6-4ed2-9db3-054e99ea7982"),
                uuid.UUID("fb48c069-33c6-4ed2-9db3-054e99ea7983"),
                uuid.UUID("fb48c069-33c6-4ed2-9db3-054e99ea7984"),
            ]
        )
        communes = [
            CommuneFactory(code_insee="30188", code_insee_unique="30188"),
            CommuneFactory(code_insee="30189", code_insee_unique="30189"),
        ]
        # Because of some denormalized fields in CommuneProcedure,
        # we can't do procedure.perimetre.add(*communes)
        for procedure in Procedure.objects.all():
            for commune in communes:
                CommuneProcedureFactory(procedure=procedure, commune=commune)
        # add perimetre
        with django_assert_num_queries(
            1  # get procedures's pk
            + 1  # batch qs
            + 1  # prefetch perimetre
            + 1  # prefetch events
        ):
            call_command("process_denormalized_procedure_fields")

        with django_assert_num_queries(
            1  # get procedures's pk
            + 1  # batch qs
            + 1  # prefetch perimetre
            + 1  # prefetch events
            + 1  # transaction savepoint
            + 1  # update
            + 1  # release transaction savepoint
        ):
            call_command("process_denormalized_procedure_fields", mode="update")

        for procedure in Procedure.objects.all():
            assert procedure.doc_type == core_enums.TypeDocument.PLUIM

    def test_ignored_procedures(self, caplog: pytest.LogCaptureFixture) -> None:
        now = timezone.now()
        yesterday_dt = now - timedelta(days=1)
        communes = [
            CommuneFactory(code_insee="30188", code_insee_unique="30188"),
            CommuneFactory(code_insee="30189", code_insee_unique="30189"),
        ]
        # Created two days ago
        procedure = self._create_inconsistent_procedure(
            communes=communes,
            params={
                "created_at": yesterday_dt - timedelta(days=2),
            },
        )

        call_command("process_denormalized_procedure_fields", yesterday_only=True)
        assert caplog.messages[-1] == "0 inconsistent procedures"
        procedure.delete()

        # Updated more than 24h ago.
        procedure = self._create_inconsistent_procedure(
            communes=communes,
            params={
                "created_at": yesterday_dt - timedelta(days=1),
                "last_updated_at": yesterday_dt - timedelta(days=1),
            },
        )
        call_command("process_denormalized_procedure_fields", yesterday_only=True)
        assert caplog.messages[-1] == "0 inconsistent procedures"
        procedure.delete()

        # Created less than 24h.
        procedure = self._create_inconsistent_procedure(
            communes=communes,
            params={
                "created_at": yesterday_dt,
                "last_updated_at": now,
            },
        )
        call_command("process_denormalized_procedure_fields", yesterday_only=True)
        assert caplog.messages[-1] == "1 inconsistent procedures"
        procedure.delete()

        # Updated less than 24h.
        procedure = self._create_inconsistent_procedure(
            communes=communes,
            params={
                "created_at": yesterday_dt - timedelta(days=1),
                "last_updated_at": yesterday_dt,
            },
        )
        call_command("process_denormalized_procedure_fields", yesterday_only=True)
        assert caplog.messages[-1] == "1 inconsistent procedures"
        procedure.delete()

        # Created today
        procedure = self._create_inconsistent_procedure(
            communes=communes,
            params={
                "created_at": now,
            },
        )
        call_command("process_denormalized_procedure_fields", yesterday_only=True)
        assert caplog.messages[-1] == "0 inconsistent procedures"
        procedure.delete()

        # Updated today
        procedure = self._create_inconsistent_procedure(
            communes=communes,
            params={
                "created_at": yesterday_dt - timedelta(days=1),
                "last_updated_at": now,
            },
        )
        call_command("process_denormalized_procedure_fields", yesterday_only=True)
        assert caplog.messages[-1] == "0 inconsistent procedures"
        procedure.delete()

    def test_inconsistent_name(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
    ) -> None:
        procedure = ProcedureFactory.build(
            id="fb48c069-33c6-4ed2-9db3-054e99ea7981",
            base_doc_type=core_enums.BaseDocumentType.PLU,
            doc_type=core_enums.BaseDocumentType.PLU,
            project=None,
            name="",
        )
        procedure.save(update_denormalized_fields=False)
        expected_csv = {
            "procedure_id": "fb48c069-33c6-4ed2-9db3-054e99ea7981",
            "dynamic_doc_type": "PLU",
            "doc_type": "PLU",
            "dynamic_departements": "",
            "departements": "",
            "dynamic_name": "Élaboration 1 PLU",
            "name": "",
            "dynamic_status": str(core_enums.ProcedureStatusChoices.EN_PROJET),
            "status": "",
            "dynamic_last_impactful_event_date": "",
            "last_impactful_event_date": "",
        }

        # Check by default.
        call_command("process_denormalized_procedure_fields")
        output = capsys.readouterr()

        reader = csv.DictReader(StringIO(output.out), delimiter=";")
        first_line = next(reader)
        assert reader.line_num == 2
        assert first_line == expected_csv

        procedure = Procedure.objects.get(pk="fb48c069-33c6-4ed2-9db3-054e99ea7981")
        assert procedure.name == ""

        assert caplog.messages[-1] == "1 inconsistent procedures"

        # Update mode
        call_command("process_denormalized_procedure_fields", mode="update")
        output = capsys.readouterr()

        reader = csv.DictReader(StringIO(output.out), delimiter=";")
        first_line = next(reader)
        assert reader.line_num == 2
        assert first_line == expected_csv
        assert caplog.messages[-1] == "1 inconsistent procedures"

        procedure = Procedure.objects.get(pk="fb48c069-33c6-4ed2-9db3-054e99ea7981")
        assert procedure.name == "Élaboration 1 PLU"

    def test_inconsistent_event_related_denormalized_fields(
        self,
        caplog: pytest.LogCaptureFixture,
        capsys: pytest.LogCaptureFixture,
    ) -> None:
        now = timezone.now()
        procedure = ProcedureFactory.build(
            id="fb48c069-33c6-4ed2-9db3-054e99ea7981",
            base_doc_type=core_enums.BaseDocumentType.PLU,
            doc_type=core_enums.BaseDocumentType.PLU,
            project=None,
            status=core_enums.ProcedureStatusChoices.OPPOSABLE,
            last_impactful_event_date="1234-01-01T02:00:00+02:00",
        )
        procedure.save(update_denormalized_fields=False)
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
            date_evenement=now,
        )
        expected_csv = {
            "procedure_id": "fb48c069-33c6-4ed2-9db3-054e99ea7981",
            "dynamic_doc_type": "PLU",
            "doc_type": "PLU",
            "dynamic_departements": "",
            "departements": "",
            "dynamic_name": "Élaboration 1 PLU",
            "name": "",
            "dynamic_status": str(core_enums.ProcedureStatusChoices.APPROUVE),
            "status": str(core_enums.ProcedureStatusChoices.OPPOSABLE),
            "dynamic_last_impactful_event_date": str(now),
            "last_impactful_event_date": "1234-01-01 00:00:00+00:00",
        }

        # Check by default.
        call_command("process_denormalized_procedure_fields")
        output = capsys.readouterr()

        reader = csv.DictReader(StringIO(output.out), delimiter=";")
        first_line = next(reader)
        assert reader.line_num == 2
        assert first_line == expected_csv

        procedure = Procedure.objects.get(pk="fb48c069-33c6-4ed2-9db3-054e99ea7981")
        assert procedure.status == core_enums.ProcedureStatusChoices.OPPOSABLE

        assert caplog.messages[-1] == "1 inconsistent procedures"

        # Update mode
        call_command("process_denormalized_procedure_fields", mode="update")
        output = capsys.readouterr()

        reader = csv.DictReader(StringIO(output.out), delimiter=";")
        first_line = next(reader)
        assert reader.line_num == 2
        assert first_line == expected_csv
        assert caplog.messages[-1] == "1 inconsistent procedures"

        procedure = Procedure.objects.get(pk="fb48c069-33c6-4ed2-9db3-054e99ea7981")
        assert procedure.status == core_enums.ProcedureStatusChoices.APPROUVE
