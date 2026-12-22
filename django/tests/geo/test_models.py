
import pytest
from django.core.exceptions import PermissionDenied

from docurba.core import models as core_models
from docurba.geo import models as geo_models
from tests.geo import factories as geo_factories


@pytest.mark.django_db
class TestMaterializedViewFlatZone:
    def test_through_zones(
        self,
    ) -> None:
        node = geo_factories.ZoneFactory(
            with_flat_old_zones=True,
        )
        parent = node.old_zones.first()
        grand_parent = parent.old_zones.first()

        geo_factories.ZoneFactory(
            with_flat_old_zones=True,
        )
        assert geo_models.ZoneThrough.objects.count() == 4
        assert geo_models.MaterializedViewFlatZone.objects.count() == 6

        assert hasattr(grand_parent, "flat_new_zones")
        assert sorted(
            grand_parent.flat_new_zones.values_list("id", flat=True)
        ) == sorted(
            [
                parent.pk,
                node.pk,
            ]
        )

        assert hasattr(node, "flat_old_zones")
        assert sorted(node.flat_old_zones.values_list("id", flat=True)) == sorted(
            [
                grand_parent.pk,
                parent.pk,
            ]
        )

    def test_denormalized_data(
        self,
    ) -> None:
        zone = geo_factories.ZoneFactory(
            with_flat_old_zones=True,
        )
        old_zones = zone.old_zones.all()
        for old_zone in old_zones:
            assert geo_models.MaterializedViewFlatZone.objects.filter(
                new_zone_id=zone.id,
                new_zone_type=zone.type,
                old_zone_id=old_zone.id,
                old_zone_type=old_zone.type,
            ).exists()

    @pytest.mark.django_db
    def test_different_path_same_flat_zone(self) -> None:
        # Two path should lead to only one flat zone.
        # grand_child --> child 1 --> zone
        # grand_child --> child 2 --> zone
        zone = geo_factories.ZoneFactory()
        zone_children = geo_factories.ZoneFactory.create_batch(2)
        zone.old_zones.add(*zone_children)
        grand_child = geo_factories.ZoneFactory()
        for child in zone_children:
            grand_child.new_zones.add(*[child])

        geo_models.MaterializedViewFlatZone().refresh()

        assert geo_models.ZoneThrough.objects.count() == 4
        assert geo_models.MaterializedViewFlatZone.objects.count() == 5

        assert sorted(zone.flat_old_zones.values_list("id", flat=True)) == sorted(
            [
                zone_children[0].pk,
                zone_children[1].pk,
                grand_child.pk,
            ]
        )

        assert sorted(
            zone_children[0].flat_old_zones.values_list("id", flat=True)
        ) == sorted([grand_child.pk])

    def test_read_only(self) -> None:
        zone = geo_factories.ZoneFactory(with_old_zones=True)
        flat_zone = zone.flat_old_zones_through.first()
        flat_zone.new_zone_id = geo_factories.ZoneFactory().pk
        with pytest.raises(PermissionDenied):
            flat_zone.save()

        with pytest.raises(PermissionDenied):
            flat_zone.delete()

        with pytest.raises(PermissionDenied):
            core_models.MaterializedViewFlatMembership.objects.create(
                member_id=geo_factories.ZoneFactory().pk,
                group_id=geo_factories.ZoneFactory().pk,
            )

        with pytest.raises(PermissionDenied):
            geo_models.MaterializedViewFlatZone.objects.bulk_create()

        zones_through = core_models.MaterializedViewFlatMembership.objects.all()
        for membership in zones_through:
            membership.group_id = geo_factories.ZoneFactory().pk

        with pytest.raises(PermissionDenied):
            zones_through.bulk_update(zones_through, fields=["group_id"])

        with pytest.raises(PermissionDenied):
            zones_through.delete()
