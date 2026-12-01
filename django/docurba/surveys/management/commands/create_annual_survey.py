import logging
from itertools import batched
from math import ceil

from django.core.management.base import BaseCommand, CommandParser
from django.db import models, transaction
from django.utils import timezone

from docurba.core import models as core_models
from docurba.surveys import models as surveys_models

BATCH_SIZE = 2000


class Command(BaseCommand):
    def add_arguments(self, parser: CommandParser) -> None:
        super().add_arguments(parser)
        parser.add_argument(
            "--wet-run", dest="wet_run", action="store_true", default=False
        )

    def handle(
        self,
        wet_run: str,
        *args: list,  # noqa: ARG002
        **options: dict,  # noqa: ARG002
    ) -> None:
        survey, _ = surveys_models.Survey.objects.get_or_create(
            name=f"Enquête annuelle {timezone.now().year}"
        )

        logger = logging.getLogger(self.__class__.__module__)
        created_answers_counter = 0
        territorial_authorities_pks = core_models.Collectivite.objects.filter(
            core_models.Collectivite.objects.that_can_hold_procedures_conditions()
            | models.Q(
                pk__in=[
                    "200048858_PETR",
                    "246200174_SIVOM",
                    "246200687_SIVOM",
                    "246700124 SIVOM",
                    "248900086_SIVOM",
                    "256901059_SIVU",
                    "256203761_SMF",
                    "257202424_SMO",
                ]
            )
        ).values_list("pk", flat=True)

        batches = ceil(len(territorial_authorities_pks) / BATCH_SIZE)
        for i, batch_pks in enumerate(
            batched(territorial_authorities_pks, BATCH_SIZE, strict=False), 1
        ):
            logger.info("Creating up to %d responses (%d/%d).", BATCH_SIZE, i, batches)
            qs = core_models.Collectivite.objects.filter(pk__in=batch_pks)
            answers_to_create = [
                surveys_models.TerritorialAuthorityValidation(
                    territorial_authority_id=territorial_authority.pk,
                    survey_id=survey.pk,
                )
                for territorial_authority in qs.iterator()
            ]
            created_answers_counter += len(answers_to_create)
            if wet_run:
                with transaction.atomic():
                    surveys_models.TerritorialAuthorityValidation.objects.bulk_create(
                        answers_to_create
                    )

        logger.info("Created %s answers.", created_answers_counter)
