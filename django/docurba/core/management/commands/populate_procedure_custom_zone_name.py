import csv
import logging
from itertools import batched
from math import ceil

from django.core.management.base import BaseCommand
from django.db import models

from docurba.core.models import Procedure

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Compute procedure.name_complement based on procedure.name"

    def add_arguments(self, parser: str) -> None:
        parser.add_argument(
            "--wet-run",
            dest="wet_run",
            action="store_true",
            help="Update procedures.name_complement",
        )

    def handle(self, *args: list, wet_run: bool, **options: dict) -> None:  # noqa: ARG002
        writer = csv.writer(self.stdout, lineterminator="\n", delimiter=";")

        writer.writerow(
            [
                "procedure_id",
                "name_complement",
                "zone_name",
                "name",
                "computed_name",
            ]
        )

        queryset = (
            Procedure.objects.exclude(
                models.Q(name__isnull=True)
                | models.Q(name="")
                | models.Q(name_complement="SCoT tenant lieu de PCAET")
            )
            .filter(
                models.Q(name_complement__startswith="SCOT")
                | models.Q(name_complement__startswith="SCoT")
                | models.Q(name_complement__startswith="SD")
            )
            .all()
        )

        procedures_pks = queryset.values_list("pk", flat=True)

        batches = ceil(len(procedures_pks) / 2000)
        for i, batch_pks in enumerate(batched(procedures_pks, 2000, strict=False), 1):
            logger.info("Checking up to %d procedures (%d/%d).", 2000, i, batches)
            qs = Procedure.objects.filter(pk__in=batch_pks).select_related(
                "collectivite_porteuse"
            )
            procedures_to_save = []
            for procedure in qs:
                procedure.custom_zone_name = (
                    procedure.name_complement.replace("SCOT ", "")
                    .replace("SCoT ", "")
                    .replace("SD ", "")
                    .strip()
                    .title()
                )
                procedure.name_complement = ""
                procedures_to_save.append(procedure)
                writer.writerow(
                    [
                        procedure.id,
                        procedure.name_complement,
                        procedure.custom_zone_name,
                        procedure.name,
                        procedure.computed_name,
                    ]
                )
            if wet_run:
                Procedure.objects.bulk_update(
                    procedures_to_save, fields=["name_complement", "custom_zone_name"]
                )
