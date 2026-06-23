import factory.fuzzy

from docurba.users.enums import PosteType, ProfileSideType
from docurba.users.models import Profile, SupabaseUser


class SupabaseUserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SupabaseUser

    class Params:
        for_snapshot = factory.Trait(
            id="1cd65b57-7027-4aa5-8d19-5e1baf8d6f09",
        )

    id = factory.Faker("uuid4")
    email = factory.Faker("email")


class ProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Profile
        skip_postgeneration_save = True

    class Params:
        for_snapshot = factory.Trait(
            user__for_snapshot=True,
            email="mail-aleatoire@example.org",
            firstname="Josianne",
            lastname="Dupont",
            poste=PosteType.DDT,
            side=ProfileSideType.ETAT,
        )
        with_jurisdiction_for_snapshot = factory.Trait(
            collectivite=factory.SubFactory(
                "tests.core.factories.CollectiviteFactory",
                for_snapshot=True,
                with_flat_members=True,
                with_flat_members__for_snapshot=True,
            ),
            verified=True,
            departement__for_snapshot=True,
        )

    user = factory.SubFactory(
        SupabaseUserFactory, email=factory.SelfAttribute("..email")
    )
    email = factory.Faker("email")
    firstname = factory.Faker("first_name", locale="fr_FR")
    lastname = factory.Faker("last_name", locale="fr_FR")
    side = factory.fuzzy.FuzzyChoice(ProfileSideType)
    poste = factory.fuzzy.FuzzyChoice(PosteType)
    other_poste: factory.List([])
    collectivite = factory.SubFactory("tests.core.factories.CollectiviteFactory")
    departement = factory.SubFactory("tests.core.factories.DepartementFactory")
