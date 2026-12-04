import logging
import secrets
import string

from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.contrib.postgres.fields import ArrayField
from django.db import connection, models, transaction
from django.db.models.functions import Now

from docurba.core import models as core_models
from docurba.users import enums as users_enums
from docurba.utils import urls as utils_urls
from docurba.utils.consumed_apis import pipedrive
from docurba.utils.emails import SendgridEmailMessage, get_email_message

logger = logging.getLogger(__name__)


class SupabaseUser(models.Model):
    """L'authentification est gérée par la fonctionnalité SSO de Supabase.

    Le schéma de cette table est géré par Supabase. Seules les colonnes intéressantes sont
    référencées ici.
    Un jour, nous pourrons utiliser le User model de Django. Pour l'instant, documentons l'existant.
    """

    id = models.UUIDField(primary_key=True)
    email = models.EmailField(verbose_name="Email", blank=True)
    last_sign_in_at = models.DateTimeField(
        verbose_name="Date de dernière connexion", db_default=Now(), editable=False
    )
    encrypted_password = models.CharField()

    class Meta:
        managed = False
        db_table = '"auth"."users"'
        verbose_name = "utilisateur supabase"
        verbose_name_plural = "utilisateurs supabase"

    def __str__(self) -> str:
        return self.email

    @classmethod
    def _random_password(cls) -> str:
        # https://docs.python.org/3/library/secrets.html#recipes-and-best-practices
        alphabet = string.ascii_letters + string.digits
        length = 20
        min_digits = 3
        while True:
            password = "".join(secrets.choice(alphabet) for _ in range(length))
            if (
                any(c.islower() for c in password)
                and any(c.isupper() for c in password)
                and sum(c.isdigit() for c in password) >= min_digits
            ):
                break
        return password

    def update_password(self, password: str | None = None) -> str:
        """Update user password handled by Supabase.

        Passwords are crypted by Supabase at the database level.
        Their client does not allow to update users' password without
        them logging in first.
        https://supabase.com/docs/reference/python/auth-resetpasswordforemail
        """
        if not password:
            password = self._random_password()

        with transaction.atomic(), connection.cursor() as cursor:
            # https://github.com/orgs/supabase/discussions/5043
            cursor.execute(
                """
                UPDATE auth.users
                SET encrypted_password = crypt(%s, gen_salt('bf'))
                WHERE id = %s;
            """,
                [password, self.id],
            )
        return password


class Profile(models.Model):
    """La table `users` étant gérée par Supabase, les informations supplémentaires concernant l'utilisateur sont conservées ici."""

    user = models.OneToOneField(
        SupabaseUser,
        verbose_name="Utilisateur",
        on_delete=models.CASCADE,
        primary_key=True,
    )
    created_at = models.DateTimeField(
        verbose_name="Date de création", db_default=Now(), editable=False
    )
    # La plupart des CharField peuvent avoir une valeur nulle ou "" en base car
    # il n'y a pas de restriction. Il faudrait changer ce comportement.
    # Pour l'instant, documentons.
    firstname = models.CharField(verbose_name="Prénom", blank=True, null=True)  # noqa: DJ001
    lastname = models.CharField(verbose_name="Nom", blank=True, null=True)  # noqa: DJ001
    email = models.EmailField(verbose_name="Email", blank=True, null=True)  # noqa: DJ001
    poste = models.CharField(  # noqa: DJ001
        verbose_name="Poste",
        choices=users_enums.PosteType,
        blank=True,
        null=True,
    )
    other_poste = ArrayField(
        verbose_name="Role(s)",
        base_field=models.CharField(choices=users_enums.RoleType, blank=True),
        blank=True,
        null=True,
        help_text="<br>".join(users_enums.RoleType.values),
    )
    departement = models.ForeignKey(
        "core.Departement",
        models.DO_NOTHING,
        db_column="departement",
        db_constraint=False,
        null=True,
        blank=True,
        to_field="code_insee",
    )
    # Les utilisateurs side PPA peuvent voir les départements listés dans cette colonne.
    # Il s'agit d'une rustine temportaire pour relier les utilisateurs à plusieurs départements
    # (et non un seul comme c'est le cas actuellement avec la colonne `departement`).
    departements = ArrayField(
        verbose_name="Départements",
        # Charfield pour permettre aux départements ne contenant qu'un chiffre de commencer par un zéro.
        base_field=models.CharField(max_length=3, blank=True),
        blank=True,
        null=True,
    )
    # Collectivite.siren or collectivite.code_insee before Collectivite had an ID.
    old_collectivite_code = models.CharField(blank=True)
    collectivite_uuid = models.UUIDField(null=True)
    collectivite = models.ForeignKey(
        "core.Collectivite",
        models.DO_NOTHING,
        db_constraint=False,
        null=True,
        blank=True,
        to_field="code_insee_unique",
    )
    tel = models.CharField(verbose_name="Téléphone", blank=True, null=True)  # noqa: DJ001
    verified = models.BooleanField(verbose_name="Vérifié", default=False)
    # La valeur `blank` ne devrait pas être autorisée car un utilisateur devrait toujours
    # avoir un `side` mais c'est le cas aujourd'hui en base.
    side = models.CharField(  # noqa: DJ001
        verbose_name="Side", choices=users_enums.ProfileSideType, null=True
    )
    region = models.ForeignKey(
        "core.region",
        models.DO_NOTHING,
        db_column="region",
        db_constraint=False,
        null=True,
        blank=True,
        to_field="code_insee",
        db_comment="Si l'utilisateur est une DREAL ou une PPA : région de son périmètre. La colonne peut être remplie pour les autres types.",
    )
    no_signup = models.BooleanField(
        verbose_name="Dépôt d'actes (no_signup)",
        default=False,
        db_comment="Si l'utilisateur passe par un depot d'acte, il est autorisé à mettre uniquement son email. Dans ce cas l'utilisateur n'a pas de compte Docurba, et no_signup sera à TRUE.",
    )
    successfully_logged_once = models.BooleanField(
        verbose_name="S'est déjà connecté", default=False
    )
    optin = models.BooleanField(
        verbose_name="Est inscrit à l'infolettre", default=False
    )
    updated_pipedrive = models.BooleanField(
        verbose_name="Est mis à jour sur Pipedrive",
        default=False,
    )
    is_admin = models.BooleanField(
        verbose_name="Super Admin",
        default=False,
        help_text="Donne tous les droits",
        db_comment="super admin bypass",
    )
    is_staff = models.BooleanField(
        verbose_name="Staff", default=False, help_text="Cache le compte"
    )
    must_update_password = models.BooleanField(
        verbose_name="mise à jour du mot de passe requise", default=False
    )

    class Meta:
        # Table created by a pre_migrate signal in apps.py.
        db_table = "profiles"
        verbose_name = "profil"

    def __str__(self) -> str:
        return f"{self.firstname} {self.lastname}"

    def delete(self, *args: list, **kwargs: dict) -> None:
        # When a SupabaseUser is deleted, Profile is deleted too.
        # But the contrary is not true.
        # See https://github.com/django/django/blob/main/django/db/models/fields/related_descriptors.py#L40-L46
        supabase_user_pk = self.user_id
        super().delete(*args, **kwargs)
        if SupabaseUser.objects.filter(pk=supabase_user_pk).exists():
            SupabaseUser.objects.get(pk=supabase_user_pk).delete()

    def update_password_email(self) -> SendgridEmailMessage:
        return get_email_message(
            to=[self.email],
            template_id="d-66f9aa1bc37c4ac7a523da021d23d026",
            template_context={
                "firstname": self.firstname,
                "lastname": self.lastname,
            },
        )

    def verified_collectivite_user_email(self) -> SendgridEmailMessage:
        if not self.collectivite_id:
            logger.error("User %s should have a collectivite", self.user_id)
            return False

        procedure = core_models.Procedure.objects.most_recently_shared_to_profile_email(
            self.email
        )
        shared_procedure_url = False
        if procedure:
            shared_procedure_url = procedure.get_absolute_url()
        return get_email_message(
            to=[self.email],
            template_id="d-0143010573f6497b86abbd4e4c96f46e",
            template_context={
                "collectivite_name": self.collectivite.nom,
                "shared_procedure_url": shared_procedure_url,
            },
        )

    def verified_etat_user_email(self) -> SendgridEmailMessage:
        if not self.departement_id:
            logger.error("User %s should have a departement", self.user_id)
            return False
        template_context = {
            "firstname": self.firstname,
            "lastname": self.lastname,
        }
        if self.poste == users_enums.PosteType.DDT:
            procedure = (
                core_models.Procedure.objects.most_recently_shared_to_profile_email(
                    self.email
                )
            )
            shared_procedure_url = False
            if procedure:
                shared_procedure_url = procedure.get_absolute_url()
            template_id = "d-939bd4723dd04edcad17e6584b7641f3"
            template_context["shared_procedure_url"] = shared_procedure_url
            template_context["departement"] = self.departement.nom
            template_context["go_to_docurba_url"] = utils_urls.get_absolute_url(
                path=f"/ddt/{self.departement.code_insee}/collectivites?mtm_campaign=sendgrid&mtm_kwd=tdbddt"
            )
        else:
            template_id = "d-3d9f4b96863d4c6e8d4c9489f6d8eb6e"
            template_context["regionName"] = self.departement.region.nom
            template_context["go_to_docurba_url"] = utils_urls.get_absolute_url(
                path=f"/trames/region-{self.departement.region.code_insee}?mtm_campaign=sendgrid&mtm_kwd=tdbdreal"
            )

        return get_email_message(
            to=[self.email],
            template_id=template_id,
            template_context=template_context,
        )

    def verify(self) -> None:
        self.verified = True
        self.save()

        if self.side == users_enums.ProfileSideType.ETAT and self.poste in [
            users_enums.PosteType.DDT,
            users_enums.PosteType.DREAL,
        ]:
            self.verified_etat_user_email().send()
            with pipedrive.PipedriveApiClient() as client:
                # This should be stored in a column, eg Collectivite.pipedrive_organization_id
                name = f"DDT {self.departement.code_insee}"
                organization = client.find_organization_by_name(name)
                if not organization:
                    message = f"organization {name} non trouvée"
                    raise pipedrive.PipedriveNotFoundError(message)
                # Can we have more than one deal per organization?
                # If a deal is a user, we should store it in a column, eg. User.pipedrive_deal_id
                deals = client.get_organization_deals(organization["id"])
                if deals:
                    for deal in deals:
                        if deal["stage_id"] in [10, 11, 12]:
                            client.update_deal(deal_id=deal["id"], stage_id=13)
                else:
                    message = f"Organisation {name} non trouvée"
                    raise pipedrive.PipedriveNotFoundError(message)

        elif self.side == users_enums.ProfileSideType.COLLECTIVITE:
            self.verified_collectivite_user_email().send()


class UserManager(DjangoUserManager):
    pass


class User(AbstractUser):
    profile = models.OneToOneField(
        Profile,
        models.DO_NOTHING,
        null=True,
        to_field="user_id",
        related_name="django_user",
    )

    objects = UserManager()

    class Meta:
        verbose_name = "utilisateur django"
        verbose_name_plural = "utilisateurs django"
