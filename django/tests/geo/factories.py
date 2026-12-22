import datetime as dt

import factory.fuzzy
from django.utils import timezone

from docurba.geo import enums as geo_enums
from docurba.geo import models as geo_models
from tests.core import factories as core_factories


class ZoneFactory(factory.django.DjangoModelFactory):
    class Params:
        for_snapshot = factory.Trait(
            code="30032",
            type=geo_enums.ZoneType.COM,
            name="Beaucaire",
            departement__for_snapshot=True,
        )

    class Meta:
        model = geo_models.Zone
        skip_postgeneration_save = True

    code = factory.fuzzy.FuzzyChoice(core_factories.COMMUNES.keys())
    type = geo_enums.ZoneType.COM
    name = factory.LazyAttribute(lambda o: core_factories.COMMUNES[o.code]["name"])
    started_at = factory.fuzzy.FuzzyDateTime(
        dt.datetime(1943, 1, 1, tzinfo=dt.UTC), (timezone.now() - dt.timedelta(days=1))
    )

    departement = factory.SubFactory(
        core_factories.DepartementFactory,
        code_insee=factory.LazyAttribute(
            lambda o: core_factories.COMMUNES[o.factory_parent.code][
                "departement_insee_code"
            ]
        ),
    )

    @factory.post_generation
    def with_old_zones(
        self,
        create: bool,  # noqa: FBT001
        extracted: list[geo_models.Zone] | None,
        **extra: dict,
    ) -> None:
        if not create or not extracted:
            return
        zones_list = extra.get("list") or ZoneFactory.create_batch(2)
        self.old_zones.add(*zones_list)
        geo_models.MaterializedViewFlatZone.refresh()

    @factory.post_generation
    def with_flat_old_zones(self, create: bool, extracted: bool, **extra: dict) -> None:  # noqa: ARG002, FBT001
        if not create or not extracted:
            return
        child = None
        grand_children = []
        child = ZoneFactory(departement__code_insee="30")
        grand_children.append(ZoneFactory(departement__code_insee="30"))

        self.old_zones.add(*[child])
        child.old_zones.add(*grand_children)

        geo_models.MaterializedViewFlatZone.refresh()
