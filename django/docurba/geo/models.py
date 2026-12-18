import datetime as dt

from django.contrib.postgres.functions import RandomUUID
from django.db import models

from docurba.geo import enums as geo_enums


class Zone(models.Model):
    DEFAULT_STARTED_AT = dt.datetime(1943, 1, 1, 0, 0, 0, tzinfo=dt.UTC)

    id = models.UUIDField(primary_key=True, db_default=RandomUUID())
    code = models.CharField(verbose_name="code", max_length=50)
    departement = models.ForeignKey(
        "core.Departement", verbose_name="département", on_delete=models.CASCADE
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

    # NOTE(cms): this model should be moved in the geo app.
    started_at = models.DateTimeField("date de début")
    ended_at = models.DateTimeField(verbose_name="date de fin", blank=True, null=True)

    old_zones = models.ManyToManyField(
        "self",
        symmetrical=False,
        related_name="new_zones",
        verbose_name="anciennes zones",
        through="geo.ZoneThrough",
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
