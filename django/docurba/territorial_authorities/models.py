from typing import Self

from django.contrib.postgres.functions import RandomUUID
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, models

from docurba.territorial_authorities import enums as authorities_enums


class TerritorialAuthorityQuerySet(models.QuerySet):
    def filter_by_siren_or_insee_code(self, code: str) -> Self:
        return self.filter(models.Q(siren=code) | models.Q(code_insee=code))

    def that_can_hold_procedures_conditions(self) -> models.Q:
        # NOTE(cms): this logic is borrowed from the convertCSVInputsToReferentiels.js script,
        # in the docurba-geo repository,
        # which was used to create the JSON files overused everywhere in the project.
        # https://github.com/MTES-MCT/docurba-geo/blob/main/convertCSVInputsToReferentiels.js#L248-L263
        return (
            models.Q(has_plan_jurisdiction=True)
            | models.Q(has_schema_jurisdiction=True)
            | models.Q(
                type__in=[
                    authorities_enums.TerritorialAuthorityType.COM,
                    *authorities_enums.TerritorialAuthorityType.epci_fiscalite_propre(),
                ]
            )
        )

    def that_can_hold_procedures(self) -> Self:
        return self.filter(self.that_can_hold_procedures_conditions())


class TerritorialAuthority(models.Model):
    id = models.UUIDField(primary_key=True, db_default=RandomUUID())
    started_at = models.DateTimeField("date de début")
    ended_at = models.DateTimeField(verbose_name="date de fin", blank=True, null=True)
    created_at = models.DateTimeField("Date de création", auto_now_add=True)
    updated_at = models.DateTimeField("Date de mise à jour", auto_now=True, null=True)
    category = models.CharField(
        choices=authorities_enums.TerritorialAuthorityCategory.choices
    )
    type = models.CharField(choices=authorities_enums.TerritorialAuthorityType.choices)
    # TODO: move this model to Geo (or better create a new one).
    department = models.ForeignKey(
        "core.Departement",
        models.DO_NOTHING,
        blank=True,
        null=True,
        related_name="territorial_authorities",
    )
    has_plan_jurisdiction = models.BooleanField(default=False)
    has_schema_jurisdiction = models.BooleanField(default=False)
    name = models.CharField()
    siren = models.CharField(blank=True, verbose_name="SIREN", max_length=9)
    update_source_type = models.CharField(
        choices=authorities_enums.UpdateSourceType.choices,
        default=authorities_enums.UpdateSourceType.BANATIC,
    )
    update_source_filename = models.CharField(blank=True)
    groups = models.ManyToManyField(
        "self",
        related_name="members",
        symmetrical=False,
        through="territorial_authorities.Membership",
    )
    flat_groups = models.ManyToManyField(
        "self",
        related_name="flat_members",
        symmetrical=False,
        through="territorial_authorities.MaterializedViewFlatMembership",
    )
    zones = models.ManyToManyField(
        "geo.Zone",
        related_name="territorial_authorities",
        through="territorial_authorities.AuthoritiesZonesThrough",
    )

    ############### Municipality only ###############
    # « Grands quartiers » can have up to 7 characters.
    # https://fr.wikipedia.org/wiki/Code_Insee
    insee_code = models.CharField(blank=True, verbose_name="code INSEE", max_length=7)
    intermunicipality = models.ForeignKey(
        "self", models.DO_NOTHING, blank=True, null=True, related_name="municipalities"
    )

    objects = TerritorialAuthorityQuerySet.as_manager()

    class Meta:
        verbose_name = "autorité territoriale"
        verbose_name_plural = "autorités territoriales"

    def __str__(self) -> str:
        return f"{self.name} ({self.insee_code or self.siren})"

    # TODO: make this model read only to force using the proxy models
    # when writing on the DB?


class Municipality(TerritorialAuthority):
    class Meta:
        proxy = True

    def __str__(self) -> str:
        return f"{self.name} ({self.insee_code})"

    def save(self, *args: list, **kwargs: dict) -> None:
        self.category = authorities_enums.TerritorialAuthorityCategory.MUNICIPALITY
        self.clean()
        super().save(*args, **kwargs)


class Intermunicipality(TerritorialAuthority):
    class Meta:
        proxy = True

    def __str__(self) -> str:
        return f"{self.name} ({self.siren})"

    def save(self, *args: list, **kwargs: dict) -> None:
        self.category = authorities_enums.TerritorialAuthorityCategory.INTERMUNICIPALITY
        self.clean()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        # TODO: database constraints.
        if self.insee_code or self.intermunicipality_id:
            raise ValidationError(
                "Seules les communes peuvent avoir un code INSEE ou une intermunicipalité."
            )
        super().clean()


class Membership(models.Model):
    from_territorial_authority = models.ForeignKey(
        "territorial_authorities.TerritorialAuthority",
        on_delete=models.CASCADE,
        related_name="to_territorial_authority_through",
        verbose_name="groupement",
    )
    to_territorial_authority = models.ForeignKey(
        "territorial_authorities.TerritorialAuthority",
        on_delete=models.RESTRICT,
        related_name="from_territorial_authority_through",
        verbose_name="membre",
    )

    class Meta:
        verbose_name = "adhésion"
        verbose_name_plural = "adhésions"
        unique_together = ("from_territorial_authority", "to_territorial_authority")

    def __str__(self) -> str:
        return f"{self.pk}"


class AuthoritiesZonesThrough(models.Model):
    territorial_authority = models.ForeignKey(
        "territorial_authorities.TerritorialAuthority",
        verbose_name="autorité territoriale",
        related_name="zone_through",
        on_delete=models.CASCADE,
    )
    zone = models.ForeignKey(
        "geo.Zone",
        verbose_name="zone",
        related_name="territorial_authority_through",
        on_delete=models.CASCADE,
    )

    class Meta:
        unique_together = ("territorial_authority", "zone")

    def __str__(self) -> str:
        return f"{self.pk}"


class MaterializedViewFlatMembershipQuerySet(models.QuerySet):
    def create(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.model.READ_ONLY_EXCEPTION_MSG)

    def bulk_create(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.model.READ_ONLY_EXCEPTION_MSG)

    def bulk_update(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.model.READ_ONLY_EXCEPTION_MSG)

    def delete(self, *args: list, **kwargs: dict) -> Exception:  # noqa: ARG002
        raise PermissionDenied(self.model.READ_ONLY_EXCEPTION_MSG)


class MaterializedViewFlatMembership(models.Model):
    READ_ONLY_EXCEPTION_MSG = (
        "MaterializedViewFlatMembership is read only because it is a materialized view."
        "Refresh the table with MaterializedViewFlatMembership.refresh()"
    )

    id = models.UUIDField(primary_key=True, db_default=RandomUUID())
    member = models.ForeignKey(
        "territorial_authorities.TerritorialAuthority",
        models.DO_NOTHING,
        related_name="flat_groups_through",
        verbose_name="Membre",
    )
    group = models.ForeignKey(
        "territorial_authorities.TerritorialAuthority",
        models.DO_NOTHING,
        related_name="flat_members_through",
        verbose_name="Groupement",
    )
    member_type = models.CharField(
        choices=authorities_enums.TerritorialAuthorityType.choices
    )
    group_type = models.CharField(
        choices=authorities_enums.TerritorialAuthorityType.choices
    )
    objects = MaterializedViewFlatMembershipQuerySet.as_manager()

    class Meta:
        # TODO: rename me when materialized_view_flat_memberships
        # will be removed.
        db_table = "materialized_view_flat_authorities_memberships"
        managed = False
        indexes = (
            models.Index(
                "member",
                name="autho_member_id_idx",
                include=("group_id",),
            ),
            models.Index(
                "group",
                name="autho_group_id_idx",
                include=("member_id",),
            ),
            models.Index(
                fields=["group_id", "member_type"],
                name="autho_group_id_member_type_idx",
                include=("member_id",),
            ),
            models.Index(
                fields=["member_id", "group_type"],
                name="autho_member_id_group_type_idx",
                include=("group_id",),
            ),
            models.Index(
                "member_type",
                name="autho_member_type_idx",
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
