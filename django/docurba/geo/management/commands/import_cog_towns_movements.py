import csv
import datetime as dt
import logging
from itertools import batched
from math import ceil
from pathlib import Path

import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser
from django.db import models, transaction
from django.utils import timezone

from docurba.geo import enums as geo_enums
from docurba.geo import models as geo_models
from docurba.utils import geo as geo_utils
from docurba.utils.date import end_of_day

pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", None)

logger = logging.getLogger(__name__)
BATCH_SIZE = 2000


def csv_import_movements(filename):
    with Path.open(filename) as f:
        reader = csv.reader(f, delimiter=",")
        next(reader)
        for line_number, line in enumerate(reader, start=1):
            yield line
            # try:
            #     code = f"{line[0]:0>5}"
            #     name = line[1]
            #     start_date = (
            #         datetime.strptime(line[2], ASP_DATE_FORMAT).date()
            #         if line[2]
            #         else None
            #     )
            #     end_date = (
            #         datetime.strptime(line[3], ASP_DATE_FORMAT).date()
            #         if line[3]
            #         else None
            #     )
            #     yield dict(
            #         code=code, name=name, start_date=start_date, end_date=end_date
            #     )
            # except Exception as e:
            #     print(f"Error on line {line_number}: {e}")
            #     raise


def create_old_zone():
    return


class Command(BaseCommand):
    def add_arguments(self, parser: CommandParser) -> None:
        super().add_arguments(parser)
        parser.add_argument("--wet-run", dest="wet_run", action="store_true")

        parser.add_argument(
            "--file-path",
            dest="file_path",
            action="store",
            help="Path of the CSV file to import",
        )

    def handle(
        self,
        file_path: str | None,
        wet_run: bool = False,  # noqa: FBT001, FBT002
        *args: list,  # noqa: ARG002
        **options: dict,  # noqa: ARG002
    ) -> None:
        file_path = (
            file_path
            or settings.APPS_DIR / "geo" / "data" / "cog_2026_mouvements_communes.csv"
        )
        df = pd.read_csv(
            file_path,
            sep=",",
            dtype={
                "TYPECOM_AV": str,
                "COM_AV": str,
                "TNCC_AV": "Int64",  # may be nullable
            },
        )
        mapping = {
            "MOD": "modification_type",
            "DATE_EFF": "date",
            "TYPECOM_AV": "town_type_before",
            "COM_AV": "town_code_before",
            "TNCC_AV": "name_type_before",
            "NCC_AV": "name_capitalized_before",
            "NCCENR_AV": "name_before",
            "LIBELLE_AV": "name_with_article_before",
            "TYPECOM_AP": "town_type_after",
            "COM_AP": "town_code_after",
            "TNCC_AP": "name_type_after",
            "NCC_AP": "name_capitalized_after",
            "NCCENR_AP": "name_after",
            "LIBELLE_AP": "name_with_article_after",
        }
        df = df.rename(columns=mapping)
        df["date"] = pd.to_datetime(df["date"], utc=True)
        df["modification_type"] = df["modification_type"].astype(int)
        df["town_code_before"] = df["town_code_before"].astype(str)
        df["town_code_after"] = df["town_code_after"].astype(str)
        df = df.set_index(["date", "modification_type"]).sort_index()
        for (date, type_), group in df.head(200).groupby(
            level=["date", "modification_type"]
        ):
            # logger.info(f"Type: {type_}, Date: {date}")
            # logger.info(group)
            first_line = group.iloc[0]
            old_zone_qs = None
            if first_line["town_type_before"]:
                old_zone_qs = geo_models.Zone.objects.filter(
                    type=first_line["town_type_before"],
                    code=first_line["town_code_before"],
                    started_at__lt=date,
                    ended_at__isnull=True,
                )
            match type_:
                # name has changed
                case 10:
                    # get_or_create old zone.
                    if not old_zone_qs.exists():
                        # Don't create the old zone twice (started_at).
                        old_zone, _ = geo_models.Zone.objects.get_or_create(
                            type=first_line["town_type_before"],
                            code=first_line["town_code_before"],
                            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
                            defaults={
                                "departement": geo_utils.department_from_postcode(
                                    first_line["town_code_before"]
                                ),
                                "name": first_line["name_before"],
                                "name_with_article": first_line[
                                    "name_with_article_before"
                                ],
                                "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[
                                    first_line["name_type_before"]
                                ],
                            },
                        )
                    else:
                        old_zone = old_zone_qs.get()
                    new_zone_created = False
                    new_zone, new_zone_created = geo_models.Zone.objects.get_or_create(
                        type=first_line["town_type_after"],
                        code=first_line["town_code_after"],
                        started_at=date,
                        defaults={
                            "departement": geo_utils.department_from_postcode(
                                first_line["town_code_after"]
                            ),
                            "name": first_line["name_after"],
                            "name_with_article": first_line["name_with_article_after"],
                            "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[
                                first_line["name_type_after"]
                            ],
                        },
                    )
                    if new_zone_created:
                        new_zone.old_zones.add(old_zone)
                        old_zone.ended_at = end_of_day(
                            date - dt.timedelta(days=1), tz=dt.UTC
                        )
                        old_zone.save()
