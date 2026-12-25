import logging

import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction

from docurba.core import models as core_models
from docurba.geo import enums as geo_enums
from docurba.geo import models as geo_models

pd.set_option("display.max_rows", 500)
pd.set_option("display.max_columns", None)

logger = logging.getLogger(__name__)
BATCH_SIZE = 2000


class Command(BaseCommand):
    def add_arguments(self, parser: CommandParser) -> None:
        super().add_arguments(parser)
        parser.add_argument("--wet-run", dest="wet_run", action="store_true")
        parser.add_argument("--towns-only", dest="towns_only", action="store_true")
        parser.add_argument(
            "--without-towns", dest="without_towns", action="store_true"
        )
        parser.add_argument(
            "--file-path",
            dest="file_path",
            action="store",
            help="Path of the CSV file to import",
        )

    def handle(
        self,
        file_path: str | None,
        towns_only: bool = False,
        without_towns: bool = False,
        wet_run: bool = False,  # noqa: FBT001, FBT002
        *args: list,  # noqa: ARG002
        **options: dict,  # noqa: ARG002
    ) -> None:
        file_path = (
            file_path or settings.APPS_DIR / "geo" / "data" / "cog_2026_communes.csv"
        )
        df = pd.read_csv(
            file_path,
            sep=",",
            dtype={
                "TYPECOM": str,
                "COM": str,
                "DEP": str,
                "TNCC": "Int64",  # Int64 because it can be nullable
                "COMPARENT": str,
            },
        )
        mapping = {
            "TYPECOM": "town_type",
            "COM": "town_code",
            "TNCC": "name_type",
            # "REG": "region",
            "DEP": "departement_code",
            # "CTCD": "collectivite_code",
            # "ARR": "arrondissement_code",
            "NCC": "name_capitalized",
            "NCCENR": "name_with_accents",
            "LIBELLE": "name_with_article",
            # "CAN": "canton_code",
            "COMPARENT": "parent_commune_code",
        }
        df = df.rename(columns=mapping)
        # Ensure NaN are converted to None.
        df = df.astype(object).where(pd.notna(df), None)
        df["town_code"] = df["town_code"].astype(str).str.zfill(5)
        df["departement_code"] = df["departement_code"].astype(str).str.zfill(2)
        df["parent_commune_code"] = df["parent_commune_code"].astype(str).str.zfill(5)
        df["departement_code"] = df["departement_code"].fillna(
            df["parent_commune_code"].astype(str).str[:2]
        )

        # Ascending order by default.
        df = df.sort_values(by="departement_code")
        # Store the original row number. +2 because there is a header.
        df["original_row_nb"] = df.index + 2

        df_towns = (df["town_type"] == "COM").sum()
        stored_towns = geo_models.Zone.objects.filter(
            type="COM", ended_at__isnull=True
        ).count()
        df_comd = (df["town_type"] == "COMD").sum()
        stored_coma = geo_models.Zone.objects.filter(
            type="COMA", ended_at__isnull=True
        ).count()
        df_coma = (df["town_type"] == "COMA").sum()
        stored_comd = geo_models.Zone.objects.filter(
            type="COMD", ended_at__isnull=True
        ).count()
        df_arm = (df["town_type"] == "ARM").sum()
        stored_arm = geo_models.Zone.objects.filter(
            type="ARM", ended_at__isnull=True
        ).count()
        logger.info(f"{df_towns=} | {stored_towns=}")
        logger.info(f"{df_comd=} | {stored_comd=}")
        logger.info(f"{df_coma=} | {stored_coma=}")
        logger.info(f"{df_arm=} | {stored_arm=}")

        towns_group = df[df["town_type"] == "COM"]
        other_towns_group = df[df["town_type"] != "COM"]

        if not without_towns:
            towns_group = towns_group.set_index("departement_code").sort_index()
        if not towns_only:
            other_towns_group = towns_group.set_index("departement_code").sort_index()

        if not without_towns:
            for (departement_code,), group in towns_group.groupby(
                level=["departement_code"]
            ):
                departement = core_models.Departement.objects.get(
                    code_insee=departement_code
                )
                for _, row in group.iterrows():
                    if wet_run:
                        with transaction.atomic():
                            # I think the get or create is missing something
                            # because there is more active towns than rows
                            # when the script is over.
                            geo_models.Zone.objects.get_or_create(
                                type="COM",
                                code=row.town_code,
                                ended_at__isnull=True,
                                defaults={
                                    "started_at": geo_models.Zone.DEFAULT_STARTED_AT,
                                    "departement": departement,
                                    "name": row.name_with_accents,
                                    "name_with_article": row.name_with_article,
                                    "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[
                                        row.name_type
                                    ],
                                },
                            )

        if not towns_only:
            for (departement_code), group in other_towns_group.groupby(
                level=["departement_code"]
            ):
                departement = core_models.Departement.objects.get(
                    code_insee=departement_code
                )
                for _, row in group.iterrows():
                    parent = geo_models.Zone.objects.filter(
                        code=row.parent_commune_code,
                        type="COM",
                        ended_at__isnull=True,
                    )
                    if not parent.exists():
                        logger.info(f"Parent not found. {row.parent_commune_code=}")
                    parent = parent.get()
                    if not wet_run:
                        new_town = geo_models.Zone.objects.filter(
                            type=town_type,
                            code=row.town_code,
                            ended_at__isnull=True,
                        )
                        if not new_town.exists():
                            logger.info(
                                f"New town should be created: {row.town_code=} {town_type=}"
                            )
                    if wet_run:
                        with transaction.atomic():
                            zone, created = geo_models.Zone.objects.get_or_create(
                                type=town_type,
                                code=row.town_code,
                                ended_at__isnull=True,
                                defaults={
                                    "started_at": geo_models.Zone.DEFAULT_STARTED_AT,
                                    "departement": parent.departement,
                                    "name": row.name_with_accents,
                                    "name_with_article": row.name_with_article,
                                    "name_type": geo_enums.NAME_CODE_TO_NAME_TYPE_MAPPING[
                                        row.name_type
                                    ],
                                },
                            )
                            parent.old_zones.add(zone)
                    else:
                        continue

        active_towns = geo_models.Zone.objects.filter(
            type="COM", ended_at__isnull=True
        ).count()
        active_deleguated_towns = geo_models.Zone.objects.filter(
            type__in=["COMA", "COMD"], ended_at__isnull=True
        ).count()
        active_arrondissements = geo_models.Zone.objects.filter(
            type="ARM", ended_at__isnull=True
        ).count()
        logger.info("Import ended.")
        logger.info(f"Active towns: {active_towns}")
        logger.info(f"Active deleguated towns: {active_deleguated_towns}")
        logger.info(f"Active arrondissements: {active_arrondissements}")
