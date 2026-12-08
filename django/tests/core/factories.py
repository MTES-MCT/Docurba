import datetime as dt
import string
import uuid
from json import loads
from pathlib import Path

import factory.fuzzy
from django.utils import timezone
from factory.random import randgen

from docurba.core import enums as core_enums
from docurba.core import models as core_models
from tests.users import factories as users_factories

REGIONS = {
    "76": "Occitanie",
    "84": "Auvergne-Rhône-Alpes",
    "93": "Provence-Alpes-Côte d'Azur",
}

# For the moment, thoses files are copied from Nuxt's middleware to share the same data.
# Same as nuxt/server-middleware/Data/regions.json
# These files have been used when populating the Django tables.
# See the `collectivites_en_base` management command.

# Subset of nuxt/server-middleware/Data/departements.json
# with departements 13, 30 and 84 and their communes.
DEPARTEMENTS_DICT = loads(
    Path(Path(__file__).parent / "geo_data" / "departements.json").read_text()
)
DEPARTEMENTS = {
    departement["code"]: {
        "name": departement["intitule"],
        "region_insee_code": departement["region"]["code"],
    }
    for departement in DEPARTEMENTS_DICT
}


def generate_communes() -> dict:
    # 661 communes
    communes = {}
    for departement in DEPARTEMENTS_DICT:
        for commune in departement["communes"]:
            communes[commune["code"]] = {
                "name": commune["intitule"],
                "departement_insee_code": departement["code"],
                "region_insee_code": departement["region"]["code"],
            }
    return communes


COMMUNES = generate_communes()


class RegionFactory(factory.django.DjangoModelFactory):
    class Params:
        for_snapshot = factory.Trait(
            code_insee="76",
            nom="Occitanie",
        )

    class Meta:
        model = core_models.Region
        django_get_or_create = ("code_insee",)

    code_insee = factory.fuzzy.FuzzyChoice(REGIONS.keys())
    nom = factory.LazyAttribute(lambda o: REGIONS[o.code_insee])


class DepartementFactory(factory.django.DjangoModelFactory):
    class Params:
        for_snapshot = factory.Trait(
            code_insee="30",
            nom="Gard",
            region=factory.SubFactory(RegionFactory, for_snapshot=True),
        )

    class Meta:
        model = core_models.Departement
        django_get_or_create = ("code_insee",)

    code_insee = factory.fuzzy.FuzzyChoice(DEPARTEMENTS.keys())
    nom = factory.LazyAttribute(lambda o: DEPARTEMENTS[o.code_insee]["name"])
    region = factory.SubFactory(
        RegionFactory,
        code_insee=factory.LazyAttribute(
            lambda o: DEPARTEMENTS[o.factory_parent.code_insee]["region_insee_code"]
        ),
    )


class CommuneFactory(factory.django.DjangoModelFactory):
    class Params:
        for_snapshot = factory.Trait(
            id=uuid.UUID("fb48c069-33c6-4ed2-9db3-054e99ea7981"),
            code_insee="30032",
            type=core_enums.CommuneType.COM,
            nom="Beaucaire",
            departement__for_snapshot=True,
        )

    class Meta:
        model = core_models.Commune

    code_insee = factory.fuzzy.FuzzyChoice(COMMUNES.keys())
    code_insee_unique = factory.SelfAttribute("code_insee")
    type = core_enums.CommuneType.COM  # Don't mess with COMD and COMA
    nom = factory.LazyAttribute(lambda o: COMMUNES[o.code_insee]["name"])
    competence_plan = False
    competence_schema = False

    departement = factory.SubFactory(
        DepartementFactory,
        code_insee=factory.LazyAttribute(
            lambda o: COMMUNES[o.factory_parent.code_insee]["departement_insee_code"]
        ),
    )


class CollectiviteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = core_models.Collectivite
        django_get_or_create = ("code_insee_unique",)
        skip_postgeneration_save = True

    class Params:
        for_snapshot = factory.Trait(
            siren="253000020",
            type=core_enums.TypeCollectivite.SMO,
            nom="Syndicat mixte d'équipement de la commune de Beaucaire",
            departement__for_snapshot=True,
            id=uuid.UUID("fb48c069-33c6-4ed2-0000-054e99ea7981"),
        )

    code_insee_unique = factory.LazyAttribute(lambda o: f"{o.siren}")
    # NOTE(cms): don't add a code_insee attribute because we don't have
    # communes as collectivite for the moment.
    # We should create a child class but it should be reflected in models.
    siren = factory.fuzzy.FuzzyText(length=8, chars=string.digits, prefix="1")
    type = factory.fuzzy.FuzzyChoice(
        [
            type_groupement
            for type_groupement in core_enums.TypeCollectivite
            if type_groupement
            not in (
                core_enums.TypeCollectivite.COM,
                core_enums.TypeCollectivite.COMA,
                core_enums.TypeCollectivite.COMD,
            )
        ]
    )

    nom = factory.LazyAttribute(
        lambda o: f"{o.type} {factory.Faker('company', locale='fr_FR')}"
    )
    competence_plan = False
    competence_schema = False
    departement = factory.SubFactory(DepartementFactory)

    @factory.post_generation
    def with_members(
        self,
        create: bool,  # noqa: FBT001
        extracted: list[core_models.Collectivite] | None,
        **extra: dict,
    ) -> None:
        if not create or not extracted:
            return
        members_list = extra.get("list") or CollectiviteFactory.create_batch(2)
        self.collectivites_adherentes.add(*members_list)
        core_models.MaterializedViewFlatMembership.refresh()

    @factory.post_generation
    def with_flat_members(self, create: bool, extracted: bool, **extra: dict) -> None:  # noqa: FBT001
        if not create or not extracted:
            return
        child = None
        grand_children = []
        if extra.get("for_snapshot", False):
            child = CollectiviteFactory(
                type=core_enums.TypeCollectivite.CC,
                departement__code_insee="30",
                nom="CC Beaucaire Terre d'Argence",
                siren="243000585",
                id="fb48c069-33c6-4ed2-8888-054e99ea7981",
            )
            communes_attrs = (
                (
                    core_enums.TypeCollectivite.COM,
                    "Beaucaire",
                    "30032",
                    "fb48c069-33c6-4ed2-9999-054e99ea7981",
                ),
                (
                    core_enums.TypeCollectivite.COM,
                    "Bellegarde",
                    "30034",
                    "fb48c069-33c6-1111-9db3-054e99ea7981",
                ),
                (
                    core_enums.TypeCollectivite.COM,
                    "Fourques",
                    "30117",
                    "fb48c069-33c6-2222-9db3-054e99ea7981",
                ),
                (
                    core_enums.TypeCollectivite.COM,
                    "Jonquières-Saint-Vincent",
                    "30135",
                    "fb48c069-33c6-3333-9db3-054e99ea7981",
                ),
                (
                    core_enums.TypeCollectivite.COM,
                    "Vallabrègues",
                    "30336",
                    "fb48c069-33c6-4444-9db3-054e99ea7981",
                ),
            )
            for attr in communes_attrs:
                grand_child = CommuneFactory(
                    type=attr[0],
                    departement__code_insee="30",
                    nom=attr[1],
                    code_insee=attr[2],
                    id=attr[3],
                )
                grand_children.append(grand_child)
        else:
            child = CollectiviteFactory(departement__code_insee="30")
            grand_children.append(CollectiviteFactory(departement__code_insee="30"))

        self.collectivites_adherentes.add(*[child])
        child.collectivites_adherentes.add(*grand_children)

        core_models.MaterializedViewFlatMembership.refresh()


class ProjectFactory(factory.django.DjangoModelFactory):
    name = factory.Faker("sentence")
    collectivite = factory.SubFactory(CollectiviteFactory)
    collectivite_porteuse = factory.SubFactory(CollectiviteFactory)
    owner = factory.SubFactory(users_factories.ProfileFactory)

    class Params:
        for_snapshot = factory.Trait(
            id=uuid.UUID("fb48c069-33c6-4ed2-9db3-054e99ea7981"),
            name="Projet d'élaboration du PLU de Nantes",
        )

    class Meta:
        model = core_models.Project
        skip_postgeneration_save = True

    @factory.post_generation
    def with_procedure(self, create: bool, extracted: bool, **extra: dict) -> None:  # noqa: FBT001
        if not create or not extracted:
            return

        ProcedureFactory(project=self, **extra)


class ProjectSharingFactory(factory.django.DjangoModelFactory):
    project = factory.SubFactory(ProjectFactory)
    shared_by = factory.SubFactory(users_factories.ProfileFactory)

    class Meta:
        model = core_models.ProjectSharing


class ProcedureFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = core_models.Procedure
        skip_postgeneration_save = True

    collectivite_porteuse = factory.SubFactory(CollectiviteFactory)
    type = "Élaboration"
    vaut_PLH = False  # noqa: N815
    vaut_PDM = False  # noqa: N815
    soft_delete = False
    doc_type = factory.LazyAttribute(lambda o: o.base_doc_type)
    parente = None
    status = None
    doublon_cache_de = None
    project = factory.SubFactory(ProjectFactory)

    class Params:
        with_parente = factory.Trait(
            parente=factory.SubFactory(
                "tests.core.factories.ProcedureFactory",
                collectivite_porteuse=factory.SelfAttribute("..collectivite_porteuse"),
            ),
            type=factory.fuzzy.FuzzyChoice(core_enums.ProcedureType.secondary()),
        )
        with_doublon = factory.Trait(
            doublon_cache_de=factory.SubFactory(
                "tests.core.factories.ProcedureFactory",
                collectivite_porteuse=factory.SelfAttribute("..collectivite_porteuse"),
            ),
        )
        for_snapshot = factory.Trait(
            pk=uuid.UUID("1cd65b57-7027-4aa5-8d19-5e1baf8d6f09"),
            collectivite_porteuse__for_snapshot=True,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            name="Élaboration du PLU de Nantes",
            project__for_snapshot=True,
        )

    @factory.post_generation
    def with_perimetre(
        self,
        create: bool,  # noqa: FBT001
        extracted: bool,  # noqa: FBT001
        **extra: dict,
    ) -> None:
        if not create or not extracted:
            return

        communes = extra.get("list")
        if extra.get("matching_profile_jurisdiction"):
            profile = extra.get("profile_jurisdiction")
            collectivite = profile.collectivite
            jurisdiction_insee_codes = collectivite.flat_members.filter(
                type=core_enums.CommuneType.COM
            ).values_list("code_insee", flat=True)
            communes = core_models.Commune.objects.filter(
                code_insee__in=jurisdiction_insee_codes
            )

        for commune in communes:
            CommuneProcedureFactory(
                procedure=self,
                commune=commune,
            )
        self.update_denormalized_fields(save=True)

    @factory.post_generation
    def with_event(self, create: bool, extracted: bool, **extra: dict) -> None:  # noqa: FBT001
        if not create or not extracted:
            return

        event_type = extra.pop("type", None) or "Prescription"
        if extra.get("category"):
            event_type = core_models.EVENT_TYPE_BY_EVENT_CATEGORY[self.base_doc_type][
                extra.pop("category")
            ][0]

        EventFactory(procedure=self, type=event_type, event_type=None, **extra)

    @factory.post_generation
    def with_topics(self, create: bool, extracted: bool, **extra: dict) -> None:  # noqa: FBT001
        if not create or not extracted:
            return

        topics = extra.pop("list", None) or core_models.Topic.objects.all()[:2]
        self.topics.add(*topics)


class CommuneProcedureFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = core_models.CommuneProcedure

    commune = factory.SubFactory(CommuneFactory)
    procedure = factory.SubFactory(ProcedureFactory)
    opposable = False


class EventTypeFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = core_models.EventType

    name = factory.LazyAttribute(
        lambda o: f"{o.document_type} {o.impact} {randgen.randbytes(16).hex()}"
    )
    document_type = factory.fuzzy.FuzzyChoice(core_models.EventType.DocumentType)
    impact = ""


class EventFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = core_models.Event

    procedure = factory.SubFactory(ProcedureFactory)
    date_evenement = factory.fuzzy.FuzzyDateTime(dt.datetime(1970, 1, 1, tzinfo=dt.UTC))
    type = factory.LazyAttribute(
        lambda o: o.event_type.name if o.event_type else "Autre"
    )
    from_sudocuh = None
    archived_at = None
    archived_by = None
    event_type = factory.SubFactory(
        EventTypeFactory,
        document_type=factory.LazyAttribute(
            lambda o: core_models.EventType.DocumentType.from_base_document_type(
                o.factory_parent.procedure.base_doc_type
            )
        ),
    )

    class Params:
        archived = factory.Trait(
            archived_by=factory.SubFactory(users_factories.ProfileFactory),
            archived_at=timezone.now(),
        )
