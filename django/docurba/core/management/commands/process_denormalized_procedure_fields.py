import csv
import logging
from copy import deepcopy
from datetime import timedelta
from itertools import batched
from math import ceil

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser
from django.db import models, transaction
from django.utils import timezone

from docurba.core.models import Commune, Event, Procedure
from docurba.utils.slack import send_slack_message

BATCH_SIZE = 2000


class Command(BaseCommand):
    def add_arguments(self, parser: CommandParser) -> None:
        super().add_arguments(parser)
        parser.add_argument(
            "--mode",
            action="store",
            dest="mode",
            type=str,
            choices=["check", "update"],
            default="check",
        )
        parser.add_argument(
            "--tell-slack", dest="tell_slack", action="store_true", default=False
        )
        parser.add_argument(
            "--yesterday-only",
            dest="yesterday_only",
            action="store_true",
            default=False,
        )

    def handle(
        self,
        mode: str,
        tell_slack: bool = False,  # noqa: FBT001, FBT002
        yesterday_only: bool = False,  # noqa: FBT001, FBT002
        *args: list,  # noqa: ARG002
        **options: dict,  # noqa: ARG002
    ) -> None:
        logger = logging.getLogger(self.__class__.__module__)

        # procedure.current_perimetre is currently not ready to be
        # cleaned automatically.
        monitored_procedure_fields = deepcopy(Procedure.DYNAMIC_TO_DENORMALIZED_FIELDS)
        monitored_procedure_fields.pop("dynamic_current_perimetre")
        procedure_normalized_and_denormalized_fields = [
            field for items in monitored_procedure_fields.items() for field in items
        ]
        writer = csv.DictWriter(
            self.stdout,
            delimiter=";",
            fieldnames=["procedure_id", *procedure_normalized_and_denormalized_fields],
            lineterminator="\n",
        )
        writer.writeheader()

        total_inconsistent_procedures_count = 0
        yesterday = (timezone.now() - timedelta(days=1)).date()
        procedures_qs = Procedure.objects.defer(None)
        if yesterday_only:
            procedures_qs = procedures_qs.filter(
                models.Q(created_at__date=yesterday.isoformat())
                | models.Q(last_updated_at__date=yesterday.isoformat())
            )
        procedures_pks = procedures_qs.values_list("pk", flat=True)

        batches = ceil(len(procedures_pks) / BATCH_SIZE)
        for i, batch_pks in enumerate(
            batched(procedures_pks, BATCH_SIZE, strict=False), 1
        ):
            logger.info("Checking up to %d procedures (%d/%d).", BATCH_SIZE, i, batches)
            qs = (
                Procedure.objects.filter(pk__in=batch_pks)
                .prefetch_related(
                    models.Prefetch(
                        "perimetre",
                        queryset=Commune.objects.select_related(
                            "departement", "collectivite_ptr"
                        ),
                    ),
                    models.Prefetch(
                        "event_set",
                        Event.objects.select_related("event_type"),
                    ),
                )
                .defer(None)
                .select_related("collectivite_porteuse")
            )
            inconsistent_procedures = [
                procedure
                for procedure in qs
                if procedure.has_inconsistent_denormalized_fields()
            ]
            total_inconsistent_procedures_count += len(inconsistent_procedures)
            for procedure in inconsistent_procedures:
                writer.writerow(
                    {
                        "procedure_id": procedure.pk,
                        **{
                            field: getattr(procedure, field)
                            for field in procedure_normalized_and_denormalized_fields
                        },
                    }
                )

            if mode == "update":
                procedures = [
                    procedure.update_denormalized_fields(save=False)
                    for procedure in inconsistent_procedures
                ]
                with transaction.atomic():
                    Procedure.objects.bulk_update(
                        procedures,
                        fields=monitored_procedure_fields.values(),
                    )

        inconsistencies_msg = (
            f"{total_inconsistent_procedures_count} inconsistent procedures"
        )
        if tell_slack:
            if total_inconsistent_procedures_count:
                send_slack_message(
                    text=inconsistencies_msg,
                    url=settings.SLACK_TECH_MONITORING_URL,
                )
        else:
            logger.info(inconsistencies_msg)
