import csv
from io import StringIO

import pytest
from django.core.management import call_command

from docurba.core import enums as core_enums
from tests.core.factories import ProcedureFactory


@pytest.mark.django_db
class TestPopulateProcedureCustomZoneName:
    @pytest.mark.parametrize(
        ("procedure_kwargs", "expected_custom_zone_name", "expected_name_complement"),
        [
            pytest.param(
                {"name": "SCOT MONTAUBAN", "name_complement": "SCOT MONTAUBAN"},
                "Montauban",
                "",
                id="SCOT",
            ),
            pytest.param(
                {
                    "name": "SCOT DE CAVAILLON/COUSTELLET/ISLE SUR SORGUE",
                    "name_complement": "SCOT DE CAVAILLON/COUSTELLET/ISLE SUR SORGUE",
                },
                "De Cavaillon/Coustellet/Isle Sur Sorgue",
                "",
                id="long_SCOT",
            ),
            pytest.param(
                {
                    "name": "SCoT du Pays de l'Anjou Bleu",
                    "name_complement": "SCoT du Pays de l'Anjou Bleu",
                },
                "Du Pays De L'Anjou Bleu",
                "",
                id="SCoT",
            ),
            pytest.param(
                {
                    "name": "SD BUGEY - COTIERE - PLAINE DE L'AIN (BUCOPA)",
                    "name_complement": "SD BUGEY - COTIERE - PLAINE DE L'AIN (BUCOPA)",
                },
                "Bugey - Cotiere - Plaine De L'Ain (Bucopa)",
                "",
                id="SD",
            ),
            pytest.param(
                {
                    "name": "ALBRET COMMUNAUTE",
                    "name_complement": "ALBRET COMMUNAUTE",
                },
                "",
                "ALBRET COMMUNAUTE",
                id="no_replacement",
            ),
            pytest.param(
                {
                    "name": "SCoT tenant lieu de PCAET",
                    "name_complement": "SCoT tenant lieu de PCAET",
                },
                "",
                "SCoT tenant lieu de PCAET",
                id="no_replacement_exception",
            ),
        ],
    )
    def test_call_command(
        self,
        procedure_kwargs: dict,
        expected_custom_zone_name: str,
        expected_name_complement: str,
        capsys: pytest.LogCaptureFixture,
    ) -> None:
        procedure = ProcedureFactory.build(
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            project=None,
            **procedure_kwargs,
        )
        procedure.save(update_denormalized_fields=False)
        call_command("populate_procedure_custom_zone_name", wet_run=True)
        output = capsys.readouterr()

        procedure.refresh_from_db()
        assert procedure.custom_zone_name == expected_custom_zone_name
        assert procedure.name == procedure_kwargs["name"]
        assert procedure.name_complement == expected_name_complement

        if expected_custom_zone_name:
            expected_csv = {
                "procedure_id": str(procedure.pk),
                "name_complement": expected_name_complement,
                "zone_name": expected_custom_zone_name,
                "name": procedure_kwargs["name"],
                "dynamic_name": procedure.dynamic_name,
            }
            reader = csv.DictReader(StringIO(output.out), delimiter=";")
            first_line = next(reader)
            assert reader.line_num == 2
            assert first_line == expected_csv
