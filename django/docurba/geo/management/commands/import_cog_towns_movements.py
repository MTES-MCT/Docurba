import datetime as dt
import logging

import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser
from django.db import models

from docurba.geo import enums as geo_enums
from docurba.geo import models as geo_models
from docurba.utils import geo as geo_utils
from docurba.utils.date import end_of_day

pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", None)

logger = logging.getLogger(__name__)
BATCH_SIZE = 2000


def get_or_create_old_zone(
    date,
    zone_type,
    code,
    name,
    name_with_article,
    name_type,
    wet_run,
    ending_reason="",
    deactivate_zone=False,
):
    zone = None
    created = None
    ending_dt = end_of_day(date - dt.timedelta(days=1), tz=dt.UTC) if date else None
    old_zone_qs = geo_models.Zone.objects.filter(
        models.Q(type=zone_type)
        & models.Q(code=code)
        & models.Q(started_at__lt=date)
        & (models.Q(ended_at__isnull=True) | models.Q(ended_at=ending_dt)),
    )
    if not old_zone_qs.exists():
        # Don't create the old zone twice (started_at).
        zone, created = get_or_create_zone(
            zone_type=zone_type,
            code=code,
            started_at=geo_models.Zone.DEFAULT_STARTED_AT,
            name=name,
            name_with_article=name_with_article,
            name_type=name_type,
            wet_run=wet_run,
        )
    else:
        zone = old_zone_qs.get()
    if deactivate_zone and wet_run:
        zone.ended_at = ending_dt
        zone.ending_reason = ending_reason
        zone.save()
    return zone, created


def get_or_create_new_town_from_restoration(group, row, date, wet_run):
    new_town_rows = group[
        (group["town_code_after"] == row.town_code_before)
        & (group["town_type_before"] == "COM")
        & (group["town_type_after"] == "COM")
    ]
    assert len(new_town_rows) == 1
    new_town_row = new_town_rows.iloc[0]
    old_zone, _ = get_or_create_old_zone(
        date=date,
        zone_type=new_town_row.town_type_before,
        code=new_town_row.town_code_before,
        name=new_town_row.name_before,
        name_with_article=new_town_row.name_with_article_before,
        name_type=new_town_row.name_type_before,
        deactivate_zone=True,
        ending_reason=geo_enums.ZoneEndingReason.RESTORATION,
        wet_run=wet_run,
    )
    new_zone, _ = get_or_create_zone(
        zone_type=new_town_row.town_type_before,
        code=new_town_row.town_code_before,
        started_at=date,
        name=new_town_row.name_before,
        name_with_article=new_town_row.name_with_article_before,
        name_type=new_town_row.name_type_before,
        wet_run=wet_run,
    )
    if wet_run:
        old_zone.new_zones.add(new_zone)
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
    else:
        new_zone, _ = get_or_create_zone(
            zone_type=new_town_row.town_type_after,
            code=new_town_row.town_code_after,
            started_at=date,
            name=new_town_row.name_after,
            name_with_article=new_town_row.name_with_article_after,
            name_type=new_town_row.name_type_after,
            wet_run=wet_run,
        )
    return new_zone, new_town_row


def get_department_if_exists(code):
    try:
        departement = geo_utils.department_from_postcode(code)
    except Exception:
        logger.info(f"Departement from {code=} not found.")
        departement = None
    return departement


def get_or_create_zone(
    zone_type,
    code,
    name,
    name_with_article,
    name_type,
    started_at=None,
    ended_at=None,
    wet_run=None,
):
    if wet_run:
        return geo_models.Zone.objects.get_or_create(
            type=zone_type,
            code=code,
            started_at=started_at,
            defaults={
                "departement": get_department_if_exists(code),
                "name": name,
                "name_with_article": name_with_article,
                "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[name_type],
            },
        )
    return None, None


def get_or_create_old_and_new_zone_from_row(
    date, row, wet_run, ending_reason="", deactivate_old_zone=False
):
    new_zone = None
    old_zone, old_zone_created = get_or_create_old_zone(
        date=date,
        zone_type=row.town_type_before,
        code=row.town_code_before,
        name=row.name_before,
        name_with_article=row.name_with_article_before,
        name_type=row.name_type_before,
        deactivate_zone=deactivate_old_zone,
        ending_reason=ending_reason,
        wet_run=wet_run,
    )
    new_zone_created = False
    new_zone, new_zone_created = get_or_create_zone(
        zone_type=row.town_type_after,
        code=row.town_code_after,
        started_at=date,
        name=row.name_after,
        name_with_article=row.name_with_article_after,
        name_type=row.name_type_after,
        wet_run=wet_run,
    )
    if new_zone_created and wet_run:
        new_zone.old_zones.add(old_zone)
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
                "TYPECOM_AP": str,
                "COM_AP": str,
                "TNCC_AP": "Int64",  # Int64 because it can be nullable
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
        df = df.astype(object).where(pd.notna(df), None)

        df["date"] = pd.to_datetime(df["date"], utc=True)
        df["town_code_before"] = df["town_code_before"].where(
            df["town_code_before"].isna(),
            df["town_code_before"].astype(str).str.zfill(5),
        )
        df["town_code_after"] = df["town_code_after"].where(
            df["town_code_after"].isna(),
            df["town_code_after"].astype(str).str.zfill(5),
        )

        df["modification_type"] = df["modification_type"].astype(int)
        # Ensure NaN are converted to None.

        # Ascending order by default.
        df = df.sort_values(by="date", ascending=True)
        # Store the original row number. +2 because there is a header.
        df["original_row_nb"] = df.index + 2

        df = df.set_index(["date", "modification_type"]).sort_index()
        for (date, type_), group in df.groupby(level=["date", "modification_type"]):
            match type_:
                # Name has changed
                case 10:
                    for row in group.itertuples():
                        get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            deactivate_old_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.NAME_UPDATE,
                        )
                # Creation or unmerging.
                case 20:
                    for row in group.itertuples():
                        if row.town_code_before is None:
                            # Raw creation
                            get_or_create_zone(
                                zone_type=row.town_type_after,
                                code=row.town_code_after,
                                started_at=date,
                                name=row.name_after,
                                name_with_article=row.name_with_article_after,
                                name_type=row.name_type_after,
                                wet_run=wet_run,
                            )
                        elif (
                            row.town_type_before == "COM"
                            and row.town_type_after == "ARM"
                        ):
                            town, _ = get_or_create_old_zone(
                                date=date,
                                zone_type=row.town_type_before,
                                code=row.town_code_before,
                                name=row.name_before,
                                name_with_article=row.name_with_article_before,
                                name_type=row.name_type_before,
                                deactivate_zone=False,
                                wet_run=wet_run,
                            )
                            arrmt, _ = get_or_create_zone(
                                zone_type=row.town_type_after,
                                code=row.town_code_after,
                                started_at=date,
                                name=row.name_after,
                                name_with_article=row.name_with_article_after,
                                name_type=row.name_type_after,
                                wet_run=wet_run,
                            )
                            town.old_zones.add(arrmt)
                        else:
                            old_zone, new_zone = (
                                get_or_create_old_and_new_zone_from_row(
                                    date=date,
                                    row=row,
                                    wet_run=wet_run,
                                    deactivate_old_zone=True,
                                    ending_reason=geo_enums.ZoneEndingReason.CREATION,
                                )
                            )
                            if old_zone.type == "ARM" and new_zone.type == "ARM":
                                town = old_zone.new_zones.filter(type="COM").first()
                                # The old arrondissement will still be part of town.old_zone. We will need to clean it manually of filter by active arrondissement.
                                if town is None:
                                    logger.info(
                                        f"This arrondissement has not been linked to its town: {new_zone.code=}"
                                    )
                                else:
                                    town.old_zones.add(new_zone)

                # Restoration from COMA or COMD.
                case 21:
                    # Treat COMA first so we can ignore rows corresponding to new towns.
                    ending_date = end_of_day(date - dt.timedelta(days=1), tz=dt.UTC)
                    group_21 = group.sort_values(by="town_type_after", ascending=False)
                    old_coma_d_group = group_21[
                        (group_21["town_type_before"] == "COMD")
                        | (group_21["town_type_before"] == "COMA")
                    ]
                    old_new_town_group = group_21[
                        (group_21["town_type_before"] == "COM")
                        & (group_21["town_type_after"] == "COM")
                    ]
                    new_towns_from_coma_d = []
                    for _, row in old_coma_d_group.iterrows():
                        old_comd, new_com = get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            deactivate_old_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.RESTORATION,
                        )
                        # Old new town
                        try:
                            old_new_town = old_comd.new_zones.exclude(
                                pk=new_com.pk
                            ).get(
                                models.Q(type="COM")
                                & (
                                    models.Q(ended_at__isnull=True)
                                    | models.Q(ended_at__gte=ending_date)
                                )
                            )
                            new_com.old_zones.add(old_new_town)
                            new_towns_from_coma_d.append(new_com)
                        except Exception:
                            logger.info("21: Old new town not found.")
                            logger.info(f"{row.original_row_nb=}")
                    for _, row in old_new_town_group.iterrows():
                        old_com, new_com = get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            deactivate_old_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.RESTORATION,
                        )
                        if new_com not in new_towns_from_coma_d:
                            delegueted_towns = (
                                old_com.old_zones.exclude(type="COM")
                                .filter(ended_at__isnull=True)
                                .all()
                            )
                            new_com.old_zones.add(*delegueted_towns)
                # Removal
                case 30:
                    for _, row in group.iterrows():
                        old_zone, _ = get_or_create_old_zone(
                            date=date,
                            zone_type=row.town_type_before,
                            code=row.town_code_before,
                            name=row.name_before,
                            name_with_article=row.name_with_article_before,
                            name_type=row.name_type_before,
                            deactivate_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.REMOVAL,
                            wet_run=wet_run,
                        )
                        if row.town_type_after and wet_run:
                            new_zone, _ = geo_models.Zone.objects.get_or_create(
                                type=row.town_type_after,
                                code=row.town_code_after,
                                started_at__lte=date,
                                ended_at__isnull=True,
                                defaults={
                                    "started_at": date,
                                    "departement": get_department_if_exists(
                                        row.town_code_after
                                    ),
                                    "name": row.name_after,
                                    "name_with_article": row.name_with_article_after,
                                    "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[
                                        row.name_type_after
                                    ],
                                },
                            )
                            old_zone.new_zones.add(new_zone)
                # Simple merger
                case 31:
                    for _, row in group.iterrows():
                        old_zone, _ = get_or_create_old_zone(
                            date=date,
                            zone_type=row.town_type_before,
                            code=row.town_code_before,
                            name=row.name_before,
                            name_with_article=row.name_with_article_before,
                            name_type=row.name_type_before,
                            deactivate_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.SIMPLE_MERGER,
                            wet_run=wet_run,
                        )
                        if wet_run:
                            qs = geo_models.Zone.objects.filter(
                                type=row.town_type_after,
                                code=row.town_code_after,
                                started_at__lte=date,
                                ended_at__isnull=True,
                            )
                            if qs.count() > 1:
                                raise Exception(
                                    f"Multiple results: {row.original_row_nb=}"
                                )

                            new_zone, _ = geo_models.Zone.objects.get_or_create(
                                type=row.town_type_after,
                                code=row.town_code_after,
                                started_at__lte=date,
                                ended_at__isnull=True,
                                defaults={
                                    "started_at": date,
                                    "departement": get_department_if_exists(
                                        row.town_code_after
                                    ),
                                    "name": row.name_after,
                                    "name_with_article": row.name_with_article_after,
                                    "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[
                                        row.name_type_after
                                    ],
                                },
                            )
                            old_zone.new_zones.add(new_zone)
                # Delegation merger
                case 32:
                    # Start by towns giving their name and INSEE code to the new town so that we can link COMD to them later.
                    com_comd_group = group.sort_values(
                        by="town_type_after", ascending=True
                    )
                    conditions = (
                        (
                            com_comd_group["town_code_before"]
                            == com_comd_group["town_code_after"]
                        )
                        & (com_comd_group["town_type_before"] == "COM")
                        & (com_comd_group["town_type_after"] == "COM")
                    )
                    new_towns_comd_groups = com_comd_group[conditions]
                    comd_groups = com_comd_group[~conditions]
                    old_towns = []
                    new_towns = []
                    for _, row in new_towns_comd_groups.iterrows():
                        old, new = get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            deactivate_old_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.DELEGATION_MERGER,
                        )
                        old_towns.append(old)
                        new_towns.append(new)
                        ending_date = end_of_day(date - dt.timedelta(days=1), tz=dt.UTC)
                        # Transfer deleguated towns.
                        deleguated_towns = old.old_zones.exclude(type="COM").filter(
                            models.Q(ended_at__isnull=True)
                            | models.Q(ended_at__gte=ending_date)
                        )
                        new.old_zones.add(*deleguated_towns)

                    for _, row in comd_groups.iterrows():
                        if row.town_type_after == "COMD":
                            new_town_rows = comd_groups[
                                (
                                    comd_groups["town_code_before"]
                                    == row.town_code_before
                                )
                                & (comd_groups["town_type_before"] == "COM")
                                & (comd_groups["town_type_after"] == "COM")
                            ]
                            if len(new_town_rows) == 1:
                                # This is not the town that gave its insee code.
                                _, comd = get_or_create_old_and_new_zone_from_row(
                                    date=date,
                                    row=row,
                                    wet_run=wet_run,
                                    deactivate_old_zone=True,
                                    ending_reason=geo_enums.ZoneEndingReason.DELEGATION_MERGER,
                                )
                                new_town_code = new_town_rows.iloc[0].town_code_after
                                ending_date = end_of_day(
                                    date - dt.timedelta(days=1), tz=dt.UTC
                                )
                                new_town = geo_models.Zone.objects.get(
                                    models.Q(code=new_town_code)
                                    & models.Q(type="COM")
                                    & (
                                        models.Q(ended_at__isnull=True)
                                        | models.Q(ended_at__gte=ending_date)
                                    )
                                    & models.Q(started_at=date)
                                )
                            elif row.town_code_before in [
                                town.code for town in new_towns
                            ]:
                                # This is the town that gave its insee code.
                                comd, _ = get_or_create_zone(
                                    zone_type=row.town_type_after,
                                    code=row.town_code_after,
                                    started_at=date,
                                    name=row.name_after,
                                    name_with_article=row.name_with_article_after,
                                    name_type=row.name_type_after,
                                    wet_run=wet_run,
                                )
                                new_town = next(
                                    town
                                    for town in new_towns
                                    if town.code == row.town_code_before
                                )
                                original_town = next(
                                    town
                                    for town in old_towns
                                    if town.code == row.town_code_before
                                )
                                comd.old_zones.add(original_town)
                            new_town.old_zones.add(comd)

                # Fusion-association
                case 33:
                    # Start by towns giving their name and INSEE code to the new town so that we can link COMA to them later.
                    com_coma_group = group.sort_values(
                        by="town_type_after", ascending=True
                    )
                    conditions = (
                        (
                            com_coma_group["town_code_before"]
                            == com_coma_group["town_code_after"]
                        )
                        & (com_coma_group["town_type_before"] == "COM")
                        & (com_coma_group["town_type_after"] == "COM")
                    )
                    new_towns_groups = com_coma_group[conditions]
                    coma_groups = com_coma_group[~conditions]
                    for _, row in new_towns_groups.iterrows():
                        get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            deactivate_old_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.ASSOCIATION_MERGER,
                        )

                    for _, row in coma_groups.iterrows():
                        if row.town_type_after == "COMA":
                            _, coma = get_or_create_old_and_new_zone_from_row(
                                date=date,
                                row=row,
                                wet_run=wet_run,
                                deactivate_old_zone=True,
                                ending_reason=geo_enums.ZoneEndingReason.ASSOCIATION_MERGER,
                            )
                            new_town_rows = coma_groups[
                                (
                                    coma_groups["town_code_before"]
                                    == row.town_code_before
                                )
                                & (coma_groups["town_type_before"] == "COM")
                                & (coma_groups["town_type_after"] == "COM")
                            ]
                            assert len(new_town_rows) == 1
                            new_town_row = new_town_rows.iloc[0]
                            new_town = geo_models.Zone.objects.filter(
                                code=new_town_row.town_code_after,
                                type="COM",
                                ended_at__isnull=True,
                                started_at=date,
                            )
                            if not new_town.exists():
                                logger.info(
                                    f"New town not found. {row.original_row_nb=}"
                                )
                            else:
                                new_town = new_town.get()
                                new_town.old_zones.add(coma)

                # From COMA to simple merger
                case 34:
                    # Start by COM to create the new town and link them to COMA or COMD after.
                    group_34 = group.sort_values(by="town_type_after", ascending=True)
                    coma_group = group_34[group_34["town_type_before"] == "COMA"]
                    com_group = group_34[group_34["town_type_before"] != "COMA"]
                    for _, row in com_group.iterrows():
                        old_zone, _ = get_or_create_old_zone(
                            date=date,
                            zone_type=row.town_type_before,
                            code=row.town_code_before,
                            name=row.name_before,
                            name_with_article=row.name_with_article_before,
                            name_type=row.name_type_before,
                            deactivate_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.FROM_COMA_TO_SIMPLE_MERGER,
                            wet_run=wet_run,
                        )
                        if wet_run:
                            new_zone, _ = geo_models.Zone.objects.get_or_create(
                                type=row.town_type_after,
                                code=row.town_code_after,
                                started_at__lte=date,
                                ended_at__isnull=True,
                                defaults={
                                    "started_at": date,
                                    "departement": get_department_if_exists(
                                        row.town_code_after
                                    ),
                                    "name": row.name_after,
                                    "name_with_article": row.name_with_article_after,
                                    "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[
                                        row.name_type_after
                                    ],
                                },
                            )
                            old_zone.new_zones.add(new_zone)

                    # TODO: refactor me. Exactly the same code as above. Only group changes.
                    for _, row in coma_group.iterrows():
                        old_zone, _ = get_or_create_old_zone(
                            date=date,
                            zone_type=row.town_type_before,
                            code=row.town_code_before,
                            name=row.name_before,
                            name_with_article=row.name_with_article_before,
                            name_type=row.name_type_before,
                            deactivate_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.FROM_COMA_TO_SIMPLE_MERGER,
                            wet_run=wet_run,
                        )
                        if wet_run:
                            new_zone, _ = geo_models.Zone.objects.get_or_create(
                                type=row.town_type_after,
                                code=row.town_code_after,
                                started_at__lte=date,
                                ended_at__isnull=True,
                                defaults={
                                    "started_at": date,
                                    "departement": get_department_if_exists(
                                        row.town_code_after
                                    ),
                                    "name": row.name_after,
                                    "name_with_article": row.name_with_article_after,
                                    "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[
                                        row.name_type_after
                                    ],
                                },
                            )
                            old_zone.new_zones.add(new_zone)
                # COMD removal
                case 35:
                    for _, row in group.iterrows():
                        # In this precise case, a COMD can be closed the same day as it was created by a 32 code. See DELUGE.
                        # We can't use the get_or_create_old_zone as it filters by started__lt=date (and not lte)!
                        ending_dt = (
                            end_of_day(date - dt.timedelta(days=1), tz=dt.UTC)
                            if date
                            else None
                        )
                        old_zone_qs = geo_models.Zone.objects.filter(
                            models.Q(type=row.town_type_before)
                            & models.Q(code=row.town_code_before)
                            & models.Q(started_at__lte=date)
                            & (
                                models.Q(ended_at__isnull=True)
                                | models.Q(ended_at=ending_dt)
                            ),
                        )
                        if not old_zone_qs.exists():
                            # Don't create the old zone twice (started_at).
                            zone, _ = get_or_create_zone(
                                zone_type=row.town_type_before,
                                code=row.town_code_before,
                                started_at=geo_models.Zone.DEFAULT_STARTED_AT,
                                name=row.name_before,
                                name_with_article=row.name_with_article_before,
                                name_type=row.name_type_before,
                                wet_run=wet_run,
                            )
                        else:
                            try:
                                zone = old_zone_qs.get()
                            except Exception:
                                logger.info("35: many old zones")
                                logger.info(f"{row.original_row_nb=}")
                                continue
                        if wet_run:
                            zone.ended_at = ending_dt
                            zone.ending_reason = geo_enums.ZoneEndingReason.COMD_REMOVAL
                            zone.save()
                case 41:
                    for _, row in group.iterrows():
                        get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            deactivate_old_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.DEPARTEMENT_UPDATE,
                        )
                case 50:
                    for _, row in group.iterrows():
                        get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            deactivate_old_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.COUNTY_TOWN_UPDATE,
                        )
                case 70:
                    # One line per change.
                    for _, row in group.iterrows():
                        old_coma, new_comd = get_or_create_old_and_new_zone_from_row(
                            date=date,
                            row=row,
                            wet_run=wet_run,
                            deactivate_old_zone=True,
                            ending_reason=geo_enums.ZoneEndingReason.FROM_COMA_TO_COMD,
                        )
                        if wet_run:
                            parent_town = old_coma.new_zones.filter(
                                models.Q(type="COM")
                                & (
                                    models.Q(ended_at__gte=date)
                                    | models.Q(ended_at__isnull=True)
                                )
                            )
                            assert parent_town.count() == 1
                            parent_town.get().old_zones.add(new_comd)
                case 71:
                    # One line per change.
                    ending_dt = (
                        end_of_day(date - dt.timedelta(days=1), tz=dt.UTC)
                        if date
                        else None
                    )
                    for _, row in group.iterrows():
                        if (
                            row.town_type_before == row.town_type_after
                            and row.town_code_before == row.town_code_after
                        ):
                            # Don't close and recreate unchanged deleguated towns.
                            continue
                        old_coma_comd = geo_models.Zone.objects.exclude(
                            type__in=["COM", row.town_type_after]
                        ).get(
                            models.Q(code=row.town_code_after)
                            & (
                                models.Q(ended_at__isnull=True)
                                | models.Q(ended_at=ending_dt)
                            ),
                        )
                        old_coma_comd.ended_at = ending_dt
                        old_coma_comd.ending_reason = (
                            geo_enums.ZoneEndingReason.COMD_RESTORATION
                        )
                        old_coma_comd.save()
                        parent_town = None
                        try:
                            parent_town = old_coma_comd.new_zones.get(
                                models.Q(type="COM")
                                & (
                                    models.Q(ended_at__isnull=True)
                                    | models.Q(ended_at__gte=ending_dt)
                                )
                            )
                        except Exception:
                            logger.info("71: parent town not found.")
                            logger.info(row.original_row_nb)

                        new_coma, _ = get_or_create_zone(
                            zone_type=row.town_type_after,
                            code=row.town_code_after,
                            name=row.name_after,
                            name_with_article=row.name_with_article_after,
                            name_type=row.name_type_after,
                            started_at=date,
                            wet_run=wet_run,
                        )
                        new_coma.old_zones.add(old_coma_comd)
                        if parent_town:
                            new_coma.new_zones.add(parent_town)

                case _:
                    continue
