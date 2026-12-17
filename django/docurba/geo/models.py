from django.db import models


class Zone(models.Model):
    id = models.UUIDField(primary_key=True)
    started_at = models.DateTimeField(
        "date de début", auto_now=False, auto_now_add=False
    )
    ended_at = models.DateTimeField(
        verbose_name="date de fin", auto_now=False, auto_now_add=False
    )
    name = models.CharField(verbose_name="nom", max_length=50)
    code = models.CharField(verbose_name="code", max_length=50)
    old_zones = models.ManyToManyField(
        "self",
        related_name="new_zones",
        verbose_name="communes fusionnées ou déléguées",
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
