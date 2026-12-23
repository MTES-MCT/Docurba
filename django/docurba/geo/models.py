import datetime as dt

from django.contrib.postgres.functions import RandomUUID
from django.core.exceptions import PermissionDenied
from django.db import connection, models

from docurba.geo import enums as geo_enums


class Zone(models.Model):
    DEFAULT_STARTED_AT = dt.datetime(1943, 1, 1, 0, 0, 0, tzinfo=dt.UTC)

    id = models.UUIDField(primary_key=True, db_default=RandomUUID())
    code = models.CharField(verbose_name="code", max_length=50)
    # NOTE(cms): this model should be moved in the geo app.
    # It may be blank when the departement does not exists anymore,
    # ie. Corse.
    # They should be imported.
    departement = models.ForeignKey(
        "core.Departement",
        verbose_name="département",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    name = models.CharField(verbose_name="nom", max_length=50)
    name_with_article = models.CharField(verbose_name="nom", max_length=50)
    name_type = models.CharField(
        choices=geo_enums.NameType,
        default=geo_enums.NameType.NO_ARTICLE_CONSONANT,
        verbose_name="Type de nom",
    )
    type = models.CharField(
        choices=geo_enums.ZoneType,
        default=geo_enums.ZoneType.COM,
        verbose_name="Type",
    )
    ending_reason = models.CharField(
        choices=geo_enums.ZoneEndingReason,
        blank=True,
        verbose_name="Raison de la clôture",
    )

    started_at = models.DateTimeField("date de début")
    ended_at = models.DateTimeField(verbose_name="date de fin", blank=True, null=True)
    created_at = models.DateTimeField("Date de création", auto_now_add=True)
    updated_at = models.DateTimeField("Date de mise à jour", auto_now=True, null=True)

    old_zones = models.ManyToManyField(
        "self",
        symmetrical=False,
        related_name="new_zones",
        verbose_name="anciennes zones",
        through="geo.ZoneThrough",
    )
    flat_old_zones = models.ManyToManyField(
        "self",
        related_name="flat_new_zones",
        through="geo.MaterializedViewFlatZone",
        symmetrical=False,
    )

    class Meta:
        verbose_name = "zone"

    def __str__(self) -> str:
        return self.name


class ZoneThrough(models.Model):
    from_zone = models.ForeignKey(
        "geo.Zone",
        verbose_name="ancienne commune",
        related_name="to_zone_through",
        on_delete=models.CASCADE,
    )
    to_zone = models.ForeignKey(
        "geo.Zone",
        verbose_name="nouvelle commune",
        related_name="from_zone_through",
        on_delete=models.CASCADE,
    )

    class Meta:
        verbose_name = "Lien entre zones"
        verbose_name_plural = "Liens entre zones"
        unique_together = ("from_zone", "to_zone")

    def __str__(self) -> str:
        return f"{self.pk}"


class MaterializedViewFlatZoneQuerySet(models.QuerySet):
    def create(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.model.READ_ONLY_EXCEPTION_MSG)

    def bulk_create(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.model.READ_ONLY_EXCEPTION_MSG)

    def bulk_update(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.model.READ_ONLY_EXCEPTION_MSG)

    def delete(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.model.READ_ONLY_EXCEPTION_MSG)


class MaterializedViewFlatZone(models.Model):
    READ_ONLY_EXCEPTION_MSG = (
        "MaterializedViewFlatZone is read only because it is a materialized view."
        "Refresh the table with MaterializedViewFlatZone.refresh()"
    )

    id = models.UUIDField(primary_key=True, db_default=RandomUUID())
    new_zone = models.ForeignKey(
        "geo.Zone",
        models.DO_NOTHING,
        related_name="flat_old_zones_through",
        verbose_name="Nouvelle zone",
    )
    old_zone = models.ForeignKey(
        "geo.Zone",
        models.DO_NOTHING,
        related_name="flat_new_zones_through",
        verbose_name="Ancienne zone",
    )
    new_zone_type = models.CharField(choices=geo_enums.ZoneType.choices)
    old_zone_type = models.CharField(choices=geo_enums.ZoneType.choices)

    objects = MaterializedViewFlatZoneQuerySet.as_manager()

    class Meta:
        db_table = "materialized_view_flat_zones"
        managed = False
        indexes = (
            models.Index(
                "new_zone",
                name="new_zone_id_idx",
                include=("old_zone_id",),
            ),
            models.Index(
                "old_zone",
                name="old_zone_id_idx",
                include=("new_zone_id",),
            ),
            models.Index(
                fields=["old_zone", "new_zone_type"],
                name="old_zone_new_zone_type_idx",
                include=("new_zone_id",),
            ),
            models.Index(
                fields=["new_zone_id", "old_zone_type"],
                name="new_zone_id_old_zone_type_idx",
                include=("old_zone_id",),
            ),
            models.Index(
                "new_zone_type",
                name="new_zone_type_idx",
            ),
        )

    def __str__(self) -> str:
        return str(self.id)

    def save_base(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.READ_ONLY_EXCEPTION_MSG)

    def delete(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.READ_ONLY_EXCEPTION_MSG)

    @classmethod
    def refresh(cls) -> None:
        with connection.cursor() as cursor:
            cursor.execute(f"REFRESH MATERIALIZED VIEW {cls._meta.db_table}")
