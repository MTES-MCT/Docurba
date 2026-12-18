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


def get_or_create_new_town_from_restoration(group, row, date, wet_run):
    new_town_rows = group[
        (group["town_code_after"] == row.town_code_before)
        & (group["town_type_before"] == "COM")
        & (group["town_type_after"] == "COM")
    ]
    assert len(new_town_rows) == 1
    new_town_row = new_town_rows.iloc[0]
    # get_or_create new zone.
    old_zone = geo_models.Zone.objects.get(
        type=new_town_row.town_type_before,
        code=new_town_row.town_code_before,
        started_at__lt=date,
        ended_at__isnull=True,
    )
    if wet_run:
        new_zone, _ = get_or_create_zone_from_row(
            zone_type=new_town_row.town_type_before,
            code=new_town_row.town_code_before,
            started_at=date,
            name=new_town_row.name_before,
            name_with_article=new_town_row.name_with_article_before,
            name_type=new_town_row.name_type_before,
        )
    old_zone.ended_at = end_of_day(date - dt.timedelta(days=1), tz=dt.UTC)
    old_zone.ending_reason = geo_enums.ZoneEndingReason.RESTORATION
    old_zone.save()
    ignored_rows = group[
        (group["town_code_before"] == new_town_row.town_code_before)
        & (group["town_code_after"] == new_town_row.town_code_before)
        & (group["town_type_before"] == "COM")
    ]
    assert len(ignored_rows) == 1
    ignored_rows = [new_town_row, ignored_rows.iloc[0]]
    return ignored_rows, old_zone, new_zone


def get_or_create_new_town_from_merger(group, row, date, wet_run):
    new_town_rows = group[
        (group["town_code_before"] == row.town_code_before)
        & (group["town_type_before"] == row.town_type_before)
        & (group["town_type_after"] == "COM")
    ]
    assert len(new_town_rows) == 1
    new_town_row = new_town_rows.iloc[0]
    # get_or_create old zone.
    new_zone_qs = geo_models.Zone.objects.filter(
        type=new_town_row.town_type_after,
        code=new_town_row.town_code_after,
        started_at__lt=date,
        ended_at__isnull=True,
    )
    if new_zone_qs.exists():
        new_zone = new_zone_qs.get()
    elif wet_run:
        new_zone, _ = get_or_create_zone_from_row(
            zone_type=new_town_row.town_type_after,
            code=new_town_row.town_code_after,
            started_at=date,
            name=new_town_row.name_after,
            name_with_article=new_town_row.name_with_article_after,
            name_type=new_town_row.name_type_after,
        )
    return new_zone, new_town_row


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


def get_or_create_zone_from_row(
    zone_type, code, name, name_with_article, name_type, started_at=None, ended_at=None
):
    return geo_models.Zone.objects.get_or_create(
        type=zone_type,
        code=code,
        started_at=started_at,
        defaults={
            "departement": geo_utils.department_from_postcode(code),
            "name": name,
            "name_with_article": name_with_article,
            "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[name_type],
        },
    )


def get_or_create_old_and_new_zone_from_row(date, row, wet_run, ending_reason=""):
    old_zone = None
    new_zone = None
    ending_dt = end_of_day(date - dt.timedelta(days=1), tz=dt.UTC)
    old_zone_qs = geo_models.Zone.objects.filter(
        models.Q(type=row.town_type_before)
        & models.Q(code=row.town_code_before)
        & models.Q(started_at__lt=date)
        & (models.Q(ended_at__isnull=True) | models.Q(ended_at=ending_dt)),
    )
    # get_or_create old zone.
    if not old_zone_qs.exists():
        if wet_run:
            # Don't create the old zone twice (started_at).
            old_zone, _ = get_or_create_zone_from_row(
                zone_type=row.town_type_before,
                code=row.town_code_before,
                started_at=geo_models.Zone.DEFAULT_STARTED_AT,
                name=row.name_before,
                name_with_article=row.name_with_article_before,
                name_type=row.name_type_before,
            )
    else:
        old_zone = old_zone_qs.get()
    new_zone_created = False
    if wet_run:
        new_zone, new_zone_created = get_or_create_zone_from_row(
            zone_type=row.town_type_after,
            code=row.town_code_after,
            started_at=date,
            name=row.name_after,
            name_with_article=row.name_with_article_after,
            name_type=row.name_type_after,
        )
        if new_zone_created:
            new_zone.old_zones.add(old_zone)
            old_zone.ended_at = ending_dt
            old_zone.ending_reason = ending_reason
            old_zone.save()
    return old_zone, new_zone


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
        # TODO: order by MOD asc
        df = pd.read_csv(
            file_path,
            sep=",",
            dtype={
                "TYPECOM_AV": str,
                "COM_AV": str,
                "TNCC_AV": "Int64",  # Int64 because it can be nullable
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
        # Ensure NaN are converted to None.
        df = df.astype(object).where(pd.notna(df), None)

        # Ascending order by default.
        df = df.sort_values(by="date")
        # Store the original row number. +2 because there is a header.
        df["original_row_nb"] = df.index + 2

        df = df.set_index(["date", "modification_type"]).sort_index()
        for (date, type_), group in df.groupby(level=["date", "modification_type"]):
            # logger.info(f"Type: {type_}, Date: {date}")
            # logger.info(group)
            # first_line = group.iloc[0]
            match type_:
                # Name has changed
                case 10:
                    for row in group.itertuples():
                        get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            ending_reason=geo_enums.ZoneEndingReason.NAME_UPDATE,
                        )
                # Creation or unmerging.
                case 20:
                    first_line = group.iloc[0]
                    if len(group) == 1 and first_line["town_code_before"] is None:
                        # Raw creation
                        if wet_run:
                            get_or_create_zone_from_row(
                                zone_type=first_line["town_type_after"],
                                code=first_line["town_code_after"],
                                started_at=date,
                                name=first_line["name_after"],
                                name_with_article=first_line["name_with_article_after"],
                                name_type=first_line["name_type_after"],
                            )
                    else:
                        for row in group.itertuples():
                            get_or_create_old_and_new_zone_from_row(
                                date=date,
                                row=row,
                                wet_run=wet_run,
                                ending_reason=geo_enums.ZoneEndingReason.CREATION,
                            )
                # Fusion-association
                case 33:
                    # Treat COMA first so we can ignore rows corresponding to new towns.
                    coma_group = group.sort_values(
                        by="town_type_after", ascending=False
                    )
                    ignored_rows = []
                    for _, row in coma_group.iterrows():
                        # row.name is the row's index.
                        matches_simple_condition = any(
                            [
                                (
                                    row.town_code_before == row.town_code_after
                                    and row.town_type_before == row.town_type_after
                                ),
                                (
                                    (
                                        row.town_code_before != row.town_code_after
                                        and row.town_type_before == row.town_type_after
                                    )
                                    and row.original_row_nb not in ignored_rows
                                ),
                            ],
                        )
                        if matches_simple_condition:
                            get_or_create_old_and_new_zone_from_row(
                                date=date,
                                row=row,
                                wet_run=wet_run,
                                ending_reason=geo_enums.ZoneEndingReason.ASSOCIATION_MERGER,
                            )
                        elif (
                            row.town_type_before == "COM"
                            and row.town_type_after == "COMA"
                        ):
                            # TODO: treat COMA separately.
                            # COM to COMA
                            _, new_coma = get_or_create_old_and_new_zone_from_row(
                                date=date,
                                row=row,
                                wet_run=wet_run,
                                ending_reason=geo_enums.ZoneEndingReason.ASSOCIATION_MERGER,
                            )
                            # Find the new commune
                            new_zone, new_town_row = get_or_create_new_town_from_merger(
                                group, row=row, date=date, wet_run=wet_run
                            )
                            new_zone.old_zones.add(new_coma)
                            ignored_rows.append(new_town_row.original_row_nb)
                        elif row.original_row_nb not in ignored_rows:
                            raise NotImplementedError(
                                f"33 error. Line {row.original_row_nb}"
                            )
                # Restoration
                case 21:
                    # From COMA or COMD.
                    # Treat COMA first so we can ignore rows corresponding to new towns.
                    group_21 = group.sort_values(by="town_type_after", ascending=False)
                    ignored_rows = []

                    for _, row in group_21.iterrows():
                        if row.original_row_nb in ignored_rows:
                            continue
                        if (
                            row.town_type_before == "COMA"
                            and row.town_type_after == "COM"
                        ):
                            get_or_create_old_and_new_zone_from_row(
                                date=date,
                                row=row,
                                wet_run=wet_run,
                                ending_reason=geo_enums.ZoneEndingReason.RESTORATION,
                            )
                            _ignored_rows, old_zone, new_zone = (
                                get_or_create_new_town_from_restoration(
                                    group=group, row=row, date=date, wet_run=wet_run
                                )
                            )
                            new_zone.old_zones.add(old_zone)
                            ignored_rows.extend(
                                [
                                    ignored_row.original_row_nb
                                    for ignored_row in _ignored_rows
                                ]
                            )

                # Delegation merger
                case 32:
                    ignored_rows = []
                    for _, row in group.iterrows():
                        if row.original_row_nb in ignored_rows:
                            continue

                        _, new_comd = get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            ending_reason=geo_enums.ZoneEndingReason.DELEGATION_MERGER,
                        )
                        new_zone, new_town_row = get_or_create_new_town_from_merger(
                            group=group, row=row, date=date, wet_run=wet_run
                        )
                        new_zone.old_zones.add(new_comd)
                        ignored_rows.append(new_town_row.original_row_nb)
