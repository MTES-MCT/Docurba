# ruff: noqa: FBT001, N803
from collections.abc import Callable
from contextlib import nullcontext as does_not_raise
from datetime import datetime, timedelta
from functools import partial

import pytest
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.utils import timezone
from freezegun import freeze_time
from pytest_django import DjangoAssertNumQueries

from docurba.core import enums as core_enums
from docurba.core import models as core_models
from tests.core.factories import (
    CollectiviteFactory,
    CommuneFactory,
    DepartementFactory,
    EventFactory,
    EventTypeFactory,
    ProcedureFactory,
    ProjectFactory,
    ProjectSharingFactory,
)
from tests.users.factories import ProfileFactory


@pytest.mark.django_db
class TestMaterializedViewFlatMembership:
    def test_through_memberships(
        self,
    ) -> None:
        grand_parent = CollectiviteFactory(
            with_flat_members=True,
        )
        parent = grand_parent.collectivites_adherentes.first()
        node = parent.collectivites_adherentes.first()

        CollectiviteFactory(
            with_flat_members=True,
        )
        assert core_models.Adhesion.objects.count() == 4
        assert core_models.MaterializedViewFlatMembership.objects.count() == 6

        assert hasattr(grand_parent, "flat_members")
        assert sorted(grand_parent.flat_members.values_list("id", flat=True)) == sorted(
            [
                parent.pk,
                node.pk,
            ]
        )

        assert hasattr(node, "flat_groups")
        assert sorted(node.flat_groups.values_list("id", flat=True)) == sorted(
            [
                grand_parent.pk,
                parent.pk,
            ]
        )

    def test_denormalized_data(
        self,
    ) -> None:
        collectivite = CollectiviteFactory(with_members=True)
        members = collectivite.adhesions.all()
        for member in members:
            assert core_models.MaterializedViewFlatMembership.objects.filter(
                member_id=member.id,
                member_type=member.type,
                group_id=collectivite.id,
                group_type=collectivite.type,
            ).exists()

    @pytest.mark.django_db
    def test_different_path_same_flat_membership(self) -> None:
        # Two path should lead to only one flat membership.
        # grand_child --> child 1 --> collectivite
        # grand_child --> child 2 --> collectivite
        collectivite = CollectiviteFactory()
        collectivite_children = CollectiviteFactory.create_batch(2)
        collectivite.collectivites_adherentes.add(*collectivite_children)
        grand_child = CollectiviteFactory()
        for child in collectivite_children:
            grand_child.adhesions.add(*[child])

        core_models.MaterializedViewFlatMembership().refresh()

        assert core_models.Adhesion.objects.count() == 4
        assert core_models.MaterializedViewFlatMembership.objects.count() == 5

        assert sorted(collectivite.flat_members.values_list("id", flat=True)) == sorted(
            [
                collectivite_children[0].pk,
                collectivite_children[1].pk,
                grand_child.pk,
            ]
        )

        assert sorted(
            collectivite_children[0].flat_members.values_list("id", flat=True)
        ) == sorted([grand_child.pk])

    def test_read_only(self) -> None:
        collectivite = CollectiviteFactory(with_members=True)
        flat_membership = collectivite.flat_members_through.first()
        flat_membership.group_id = CollectiviteFactory().pk
        with pytest.raises(PermissionDenied):
            flat_membership.save()

        with pytest.raises(PermissionDenied):
            flat_membership.delete()

        with pytest.raises(PermissionDenied):
            core_models.MaterializedViewFlatMembership.objects.create(
                member_id=CollectiviteFactory().pk, group_id=CollectiviteFactory().pk
            )

        with pytest.raises(PermissionDenied):
            core_models.MaterializedViewFlatMembership.objects.bulk_create()

        memberships = core_models.MaterializedViewFlatMembership.objects.all()
        for membership in memberships:
            membership.group_id = CollectiviteFactory().pk

        with pytest.raises(PermissionDenied):
            memberships.bulk_update(memberships, fields=["group_id"])

        with pytest.raises(PermissionDenied):
            memberships.delete()


@pytest.mark.django_db
class TestProcedureQuerySet:
    def test_exclude_archived(self) -> None:
        procedure = ProcedureFactory()
        ProcedureFactory(doublon_cache_de=procedure)
        ProcedureFactory(soft_delete=True)
        procedures = core_models.Procedure.objects.exclude_archived()
        assert len(procedures) == 1
        assert procedures[0] == procedure

    def test_filter_principale(self) -> None:
        procedure = ProcedureFactory()
        ProcedureFactory(parente=procedure)
        procedures = core_models.Procedure.objects.filter_principale()
        assert len(procedures) == 1
        assert procedures[0] == procedure

    def test_most_recently_shared_to_profile_email(self) -> None:
        guest = ProfileFactory()
        # Old sharing
        ProjectSharingFactory(
            user_email=guest.email,
            project__with_procedure=True,
            project__with_procedure__is_principale=True,
            role=core_enums.ProjectSharingRoleType.WRITE_FRISE,
            created_at=timezone.now() - timedelta(days=2),
        )
        sharing = ProjectSharingFactory(
            user_email=guest.email,
            project__with_procedure=True,
            project__with_procedure__is_principale=True,
            role=core_enums.ProjectSharingRoleType.WRITE_FRISE,
            created_at=timezone.now(),
        )
        expected_procedure = sharing.project.procedures.order_by("created_at").last()
        # Procedure is not principal.
        ProjectSharingFactory(
            user_email=guest.email,
            project__with_procedure=True,
            project__with_procedure__is_principale=False,
            role="write_frise",
        )
        # Project without procedure.
        ProjectSharingFactory(
            user_email=guest.email,
            role="write_frise",
        )
        # Wrong role
        ProjectSharingFactory(
            user_email=guest.email,
            project__with_procedure=True,
            project__with_procedure__is_principale=False,
            role="read",
        )

        # Other user
        ProjectSharingFactory(
            user_email="marthe@tarascon.com",
            project__with_procedure=True,
            project__with_procedure__is_principale=False,
            role="write_frise",
        )
        result = core_models.Procedure.objects.most_recently_shared_to_profile_email(
            email=guest.email
        )
        assert isinstance(result, core_models.Procedure) is True
        assert result == expected_procedure


class TestProcedureCommunesCounts:
    @pytest.mark.django_db
    def test_procedure_sectorielle_perimetre_inferieur_adhesions(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        collectivite = CollectiviteFactory(
            with_flat_members=True, with_flat_members__for_snapshot=True
        )
        communes_enfant = [
            core_models.Commune.objects.get(code_insee="30032"),
            core_models.Commune.objects.get(code_insee="30034"),
        ]

        procedure_sectorielle = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=communes_enfant,
        )
        with django_assert_num_queries(1):
            procedure_sectorielle_with_counts = core_models.Procedure.objects.get(
                id=procedure_sectorielle.id
            )
            assert (
                procedure_sectorielle_with_counts.perimetre_without_deleguees_count == 2
            )
            assert (
                procedure_sectorielle_with_counts.collectivite_porteuse_communes_adherentes_count
                == 5
            )
            assert procedure_sectorielle_with_counts.is_sectoriel_consolide

    @pytest.mark.django_db
    def test_procedure_plusieurs_communes_non_sectorielle(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        collectivite = CollectiviteFactory(
            with_flat_members=True, with_flat_members__for_snapshot=True
        )
        procedure_non_sectorielle = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=core_models.Commune.objects.all(),
        )

        with django_assert_num_queries(1):
            procedure_non_sectorielle_with_counts = core_models.Procedure.objects.get(
                id=procedure_non_sectorielle.id
            )
            assert (
                procedure_non_sectorielle_with_counts.perimetre_without_deleguees_count
                == 5
            )
            assert (
                procedure_non_sectorielle_with_counts.collectivite_porteuse_communes_adherentes_count
                == 5
            )
            assert not procedure_non_sectorielle_with_counts.is_sectoriel_consolide

    @pytest.mark.django_db
    def test_procedure_une_commune_non_sectorielle(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        collectivite = CollectiviteFactory(
            with_flat_members=True, with_flat_members__for_snapshot=True
        )
        commune_enfant = core_models.Commune.objects.get(code_insee="30032")

        procedure = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune_enfant],
        )

        with django_assert_num_queries(1):
            procedure_with_counts = core_models.Procedure.objects.get(id=procedure.id)
            assert procedure_with_counts.perimetre_without_deleguees_count == 1
            assert (
                procedure_with_counts.collectivite_porteuse_communes_adherentes_count
                == 5
            )
            assert not procedure_with_counts.is_sectoriel_consolide

    @pytest.mark.django_db
    def test_exclut_commune_deleguee_du_perimetre_count(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        collectivite = CollectiviteFactory()

        commune_enfant = CommuneFactory()
        commune_enfant.adhesions.add(collectivite)

        commune_deleguee = CommuneFactory(nouvelle=commune_enfant)

        core_models.MaterializedViewFlatMembership.refresh()

        procedure = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune_enfant, commune_deleguee],
        )

        with django_assert_num_queries(1):
            procedure_with_counts = core_models.Procedure.objects.get(id=procedure.id)
            assert procedure_with_counts.perimetre_without_deleguees_count == 1
            assert (
                procedure_with_counts.collectivite_porteuse_communes_adherentes_count
                == 1
            )

    @pytest.mark.django_db
    def test_retourne_zero_quand_pas_de_commune(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        collectivite = CollectiviteFactory()

        core_models.MaterializedViewFlatMembership.refresh()

        procedure = ProcedureFactory(
            collectivite_porteuse=collectivite,
            base_doc_type=core_enums.BaseDocumentType.PLU,
        )

        with django_assert_num_queries(1):
            procedure_with_counts = core_models.Procedure.objects.get(id=procedure.id)
            assert procedure_with_counts.perimetre_without_deleguees_count == 0
            assert (
                procedure_with_counts.collectivite_porteuse_communes_adherentes_count
                == 0
            )


def test_tous_document_types_ont_event_category() -> None:
    assert list(core_enums.BaseDocumentType) == list(
        core_models.EVENT_CATEGORY_BY_DOC_TYPE.keys()
    )


@pytest.mark.django_db
class TestCollectivite:
    def test_code_insee_integrity(self) -> None:
        departement = DepartementFactory(code_insee="30")
        collectivite = CollectiviteFactory.build(
            type=core_enums.TypeCollectivite.CC,
            code_insee="12345",
            departement=departement,
        )
        with pytest.raises(
            ValidationError, match=r"Seules les communes peuvent avoir un code INSEE."
        ):
            collectivite.save()

        collectivite = CollectiviteFactory.build(
            type=core_enums.TypeCollectivite.COM,
            code_insee="12345",
            departement=departement,
        )
        with does_not_raise():
            collectivite.save()

    def test_filter_by_code(self) -> None:
        collectivite_with_siren = CollectiviteFactory(siren="123456789", code_insee="")
        collectivite_with_code_insee = CollectiviteFactory(
            siren="", code_insee="12345", type=core_enums.CommuneType.COM
        )
        siren_results = core_models.Collectivite.objects.filter_by_code(
            collectivite_with_siren.siren
        )
        code_insee_results = core_models.Collectivite.objects.filter_by_code(
            collectivite_with_code_insee.code_insee
        )
        assert collectivite_with_siren in siren_results
        assert collectivite_with_code_insee not in siren_results
        assert collectivite_with_siren not in code_insee_results
        assert collectivite_with_code_insee in code_insee_results

    def test_that_can_hold_procedures(self) -> None:
        collectivite_without_jurisdiction_without_tax_system = CollectiviteFactory(
            type=core_enums.TypeCollectivite.SIVU,
            competence_plan=False,
            competence_schema=False,
        )
        collectivite_without_jurisdiction_with_tax_system = CollectiviteFactory(
            type=core_enums.TypeCollectivite.CC,
            competence_plan=False,
            competence_schema=False,
        )
        collectivite_with_jurisdiction_plan = CollectiviteFactory(
            type=core_enums.TypeCollectivite.SIVU,
            competence_plan=True,
            competence_schema=False,
        )
        collectivite_with_jurisdiction_schema = CollectiviteFactory(
            type=core_enums.TypeCollectivite.SIVU,
            competence_plan=False,
            competence_schema=True,
        )
        results = core_models.Collectivite.objects.that_can_hold_procedures()
        assert collectivite_without_jurisdiction_without_tax_system not in results
        assert collectivite_without_jurisdiction_with_tax_system in results
        assert collectivite_with_jurisdiction_plan in results
        assert collectivite_with_jurisdiction_schema in results


@pytest.mark.django_db
class TestProcedure:
    def test_is_schema(self) -> None:
        assert not core_models.Procedure(
            base_doc_type=core_enums.BaseDocumentType.CC
        ).is_schema
        assert not core_models.Procedure(
            base_doc_type=core_enums.BaseDocumentType.PLU
        ).is_schema
        assert not core_models.Procedure(
            base_doc_type=core_enums.BaseDocumentType.PLU
        ).is_schema
        assert not core_models.Procedure(
            vaut_PDM=True, base_doc_type=core_enums.BaseDocumentType.PLU
        ).is_schema
        assert not core_models.Procedure(
            vaut_PLH=True, base_doc_type=core_enums.BaseDocumentType.PLU
        ).is_schema

        assert core_models.Procedure(
            base_doc_type=core_enums.BaseDocumentType.SCOT
        ).is_schema
        assert core_models.Procedure(
            base_doc_type=core_enums.BaseDocumentType.SD
        ).is_schema

    def test_liable_a_collectivite_porteuse_inexistante(self) -> None:
        """Tant que l'on ne gère pas bien les communes des anciens COG."""
        ProcedureFactory(collectivite_porteuse_id=12)

        assert core_models.Procedure.objects.count() == 1

    def test_liable_a_commune_inexistante(self) -> None:
        """Tant que l'on ne gère pas bien les communes des anciens COG."""
        procedure = ProcedureFactory()
        procedure.perimetre.through.objects.create(
            collectivite_code=12,
            collectivite_type="COM",
            commune_id="12_COM",
            procedure=procedure,
        )

        assert procedure.perimetre.through.objects.count() == 1

    @pytest.mark.parametrize(
        "procedure_type",
        [core_enums.ProcedureType.ABROGATION, core_enums.ProcedureType.ELABORATION],
    )
    def test_principal_type(self, procedure_type: core_enums.ProcedureType) -> None:
        assert (
            core_models.Procedure(type=procedure_type).type
            in core_enums.ProcedureType.principal()
        )

    @pytest.mark.parametrize(
        "procedure_type",
        [
            core_enums.ProcedureType.MISE_A_JOUR,
            core_enums.ProcedureType.MISE_EN_COMPATIBILITE,
            core_enums.ProcedureType.MODIFICATION,
            core_enums.ProcedureType.MODIFICATION_SIMPLIFIEE,
            core_enums.ProcedureType.REVISION_MS_RA,
            core_enums.ProcedureType.REVISION_ALLEGEE,
            core_enums.ProcedureType.REVISION_SIMPLIFIEE,
        ],
    )
    def test_secondary_type(self, procedure_type: core_enums.ProcedureType) -> None:
        assert (
            core_models.Procedure(type=procedure_type).type
            in core_enums.ProcedureType.secondary()
        )

    def test_dynamic_name(self) -> None:

        procedure = ProcedureFactory(
            collectivite_porteuse__for_snapshot=True,
            type=core_enums.ProcedureType.ABROGATION,
            base_doc_type=core_enums.BaseDocumentType.PLU,
        )
        assert (
            procedure.dynamic_name
            == "Abrogation 1 PLU Syndicat mixte d'équipement de la commune de Beaucaire"
        )

        # With custom zone name
        procedure = ProcedureFactory(
            collectivite_porteuse__for_snapshot=True,
            type=core_enums.ProcedureType.ABROGATION,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            custom_zone_name="de la Terre d'Argence",
        )
        assert procedure.dynamic_name == "Abrogation 1 PLU de la Terre d'Argence"

        # With name complement
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.ABROGATION,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse__for_snapshot=True,
            name_complement="complément du nom",
        )
        assert (
            procedure.dynamic_name
            == "Abrogation 1 PLU Syndicat mixte d'équipement de la commune de Beaucaire - complément du nom"
        )

        # With numero
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.REVISION,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse__for_snapshot=True,
            numero="5",
        )
        assert (
            procedure.dynamic_name
            == "Révision 5 PLU Syndicat mixte d'équipement de la commune de Beaucaire"
        )

        # With custom zone name, numero and name complement
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.REVISION,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse__for_snapshot=True,
            custom_zone_name="de la Terre d'Argence",
            numero="5",
            name_complement="prescrit le 6 janvier 2010",
        )
        assert (
            procedure.dynamic_name
            == "Révision 5 PLU de la Terre d'Argence - prescrit le 6 janvier 2010"
        )

        # With a "sectoriel" PLU.
        communes = CommuneFactory.create_batch(3)
        collectivite_porteuse = CollectiviteFactory(
            nom="Syndicat mixte d'équipement de la commune de Beaucaire",
            with_members=True,
            with_members__list=communes,
        )
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.ELABORATION,
            collectivite_porteuse=collectivite_porteuse,
            with_perimetre=True,
            with_perimetre__list=communes[:2],
            base_doc_type=core_enums.TypeDocument.PLU,
        )
        assert (
            procedure.dynamic_name
            == "Elaboration 1 PLUiS Syndicat mixte d'équipement de la commune de Beaucaire"
        )

    def test_short_name(self) -> None:
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.REVISION,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse__for_snapshot=True,
            numero="5",
            name_complement="complément de nom",
        )
        assert procedure.short_name == "Révision 5 PLU"

    def test_short_name_with_zone_name(self) -> None:
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.REVISION,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse__for_snapshot=True,
            numero="5",
            name_complement="complément du nom",
        )
        assert (
            procedure.short_name_with_zone_name
            == "Révision 5 PLU Syndicat mixte d'équipement de la commune de Beaucaire"
        )

    @pytest.mark.django_db
    def test_zone_name(self, django_assert_num_queries: DjangoAssertNumQueries) -> None:
        collectivite_porteuse = CollectiviteFactory(
            nom="CC de la Terre d'Argence", type=core_enums.TypeCollectivite.CC
        )

        # Zone composed of one town.
        procedure = ProcedureFactory(
            with_perimetre=True,
            with_perimetre__list=[CommuneFactory(nom="Beaucaire")],
            collectivite_porteuse=collectivite_porteuse,
        )
        assert procedure.zone_name == "Beaucaire"

        # Zone composed of two towns.
        procedure = ProcedureFactory(
            with_perimetre=True,
            with_perimetre__list=[
                CommuneFactory(nom="Beaucaire"),
                CommuneFactory(nom="Argilliers"),
            ],
            collectivite_porteuse=collectivite_porteuse,
        )
        assert procedure.zone_name == "CC de la Terre d'Argence"

        # Zone composed of two towns but only one is active.
        procedure = ProcedureFactory(
            with_perimetre=True,
            with_perimetre__list=[
                CommuneFactory(nom="Beaucaire"),
                CommuneFactory(nom="Argilliers", type=core_enums.CommuneType.COMD),
            ],
            collectivite_porteuse=collectivite_porteuse,
        )
        assert procedure.zone_name == "CC de la Terre d'Argence"

        # Zone has a delegated town.
        procedure = ProcedureFactory(
            with_perimetre=True,
            with_perimetre__list=[
                CommuneFactory(nom="Beaucaire"),
                CommuneFactory(nom="Nîmes"),
                CommuneFactory(nom="Argilliers", type=core_enums.CommuneType.COMD),
            ],
            collectivite_porteuse=collectivite_porteuse,
        )
        assert procedure.zone_name == "CC de la Terre d'Argence"

        # Zone has a delegated town. The procedure has effect only on this delegated town.
        delegated_town = CommuneFactory(
            nom="Argilliers",
            type=core_enums.CommuneType.COMD,
            code_insee="30013",
        )
        procedure = ProcedureFactory(
            with_perimetre=True,
            with_perimetre__list=[
                CommuneFactory(nom="Beaucaire", code_insee="30032"),
                CommuneFactory(nom="Nîmes", code_insee="30189"),
                delegated_town,
            ],
            collectivite_porteuse=collectivite_porteuse,
        )
        delegated_town_through = procedure.perimetre_through.get(
            commune_id=delegated_town.id
        )
        delegated_town_through.opposable = True
        delegated_town_through.save()

        # Assert num queries when the method is called with a prefetch.
        # - With a prefetch.
        with (
            django_assert_num_queries(2),
        ):
            procedure = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "perimetre", queryset=core_models.Commune.objects.with_opposable()
                )
            ).get(pk=procedure.pk)

        with (
            django_assert_num_queries(0),
        ):
            assert procedure.zone_name == "Argilliers"

    @pytest.mark.django_db
    def test_numero_principal_procedure(self) -> None:
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.ABROGATION, numero=4, project=None
        )
        assert procedure.numero == "1"
        assert procedure.is_principale is True
        # Don't override the number when updating the object.
        procedure.numero = "2"
        procedure.save()
        assert procedure.numero == "2"

    @pytest.mark.django_db
    def test_numero_secondary_procedure(self) -> None:
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.MISE_A_JOUR,
            numero="4",
            project=None,
            with_parente=True,
        )
        assert procedure.numero == "4"
        assert procedure.is_principale is False

    @pytest.mark.django_db
    def test_numero_prinipal_procedure__revision(self) -> None:
        procedure = ProcedureFactory(
            type=core_enums.ProcedureType.REVISION, numero="4", project=None
        )
        assert procedure.numero == "4"
        assert procedure.is_principale is True

    @pytest.mark.django_db
    def test_get_collectivite_porteuse(self) -> None:
        collectivite_without_jurisdiction = CollectiviteFactory(
            type=core_enums.TypeCollectivite.CC,
            competence_plan=False,
            competence_schema=False,
        )
        collectivite_with_jurisdiction = CollectiviteFactory(
            type=core_enums.TypeCollectivite.CC,
            competence_plan=True,
            competence_schema=True,
        )
        intermunicipality = CollectiviteFactory(
            type=core_enums.TypeCollectivite.CC,
            competence_plan=True,
            competence_schema=True,
        )
        commune_with_jurisdiction = CommuneFactory(
            type=core_enums.TypeCollectivite.COM,
            competence_plan=True,
            competence_schema=True,
            intercommunalite=intermunicipality,
        )
        commune_without_jurisdiction = CommuneFactory(
            type=core_enums.TypeCollectivite.COM,
            competence_plan=False,
            competence_schema=False,
            intercommunalite=intermunicipality,
        )
        for doc_type in [core_enums.TypeDocument.PLU, core_enums.TypeDocument.SCOT]:
            assert (
                core_models.Procedure.get_collectivite_porteuse(
                    collectivite=collectivite_without_jurisdiction, doc_type=doc_type
                )
                == collectivite_without_jurisdiction
            )
            assert (
                core_models.Procedure.get_collectivite_porteuse(
                    collectivite=collectivite_with_jurisdiction, doc_type=doc_type
                )
                == collectivite_with_jurisdiction
            )
            assert (
                core_models.Procedure.get_collectivite_porteuse(
                    collectivite=commune_with_jurisdiction, doc_type=doc_type
                )
                == commune_with_jurisdiction
            )
            assert (
                core_models.Procedure.get_collectivite_porteuse(
                    collectivite=commune_without_jurisdiction, doc_type=doc_type
                )
                == intermunicipality
            )


@pytest.mark.django_db
class TestProcedureDenormalizedFields:
    def test_has_inconsistent_denormalized_fields(self) -> None:
        communes = [
            CommuneFactory(nom="Ners", code_insee="30188"),
            CommuneFactory(nom="Nîmes", code_insee="30189"),
        ]
        collectivite_porteuse = CollectiviteFactory(with_members=communes)
        procedure = ProcedureFactory.build(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PDM=True,
            doc_type="PLU",
            cached_perimetre=communes,
            collectivite_porteuse=collectivite_porteuse,
        )
        procedure.name = procedure.dynamic_name
        assert procedure.has_inconsistent_denormalized_fields() is True
        procedure = ProcedureFactory.build(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            doc_type=core_enums.TypeDocument.PLUI,
            cached_perimetre=communes,
            collectivite_porteuse=collectivite_porteuse,
            current_perimetre=[
                {"name": "Ners", "inseeCode": "30188"},
                {"name": "Nîmes", "inseeCode": "30189"},
            ],
            departements=["30"],
        )
        procedure.name = procedure.dynamic_name
        assert procedure.has_inconsistent_denormalized_fields() is False
        # name
        procedure = ProcedureFactory.build(
            for_snapshot=True,
            name="",
        )
        assert procedure.has_inconsistent_denormalized_fields() is True

    def test_update_denormalized_fields__doc_type(self) -> None:
        communes = [
            CommuneFactory(code_insee="30188"),
            CommuneFactory(code_insee="30189"),
        ]
        collectivite_porteuse = CollectiviteFactory(with_members=communes)

        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            project=None,
            cached_perimetre=communes,
            collectivite_porteuse=collectivite_porteuse,
        )
        procedure.vaut_PDM = True
        procedure = procedure.update_denormalized_fields(save=False)
        assert procedure.doc_type == core_enums.TypeDocument.PLUIM

        procedure.refresh_from_db()
        procedure.vaut_PDM = True
        assert procedure.doc_type == core_enums.TypeDocument.PLUI

        procedure = procedure.update_denormalized_fields(save=True)
        procedure.refresh_from_db()
        assert procedure.doc_type == core_enums.TypeDocument.PLUIM

    def test_update_on_save__doc_type(self) -> None:
        communes = [
            CommuneFactory(code_insee="30188"),
            CommuneFactory(code_insee="30189"),
        ]
        collectivite_porteuse = CollectiviteFactory(with_members=communes)

        procedure = ProcedureFactory.build(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PDM=True,
            doc_type=core_enums.TypeDocument.PLUI,
            cached_perimetre=communes,
            collectivite_porteuse=collectivite_porteuse,
            project=None,
        )
        assert procedure.has_inconsistent_denormalized_fields() is True
        procedure.save()
        assert procedure.has_inconsistent_denormalized_fields() is False
        assert procedure.doc_type == core_enums.TypeDocument.PLUIM

    def test_update_on_save__doc_type__skip_denormalized_fields(self) -> None:
        communes = [
            CommuneFactory(code_insee="30188"),
            CommuneFactory(code_insee="30189"),
        ]
        collectivite_porteuse = CollectiviteFactory(with_members=communes)

        procedure = ProcedureFactory.build(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PDM=True,
            doc_type=core_enums.TypeDocument.PLUI,
            cached_perimetre=communes,
            collectivite_porteuse=collectivite_porteuse,
            project=None,
        )
        assert procedure.has_inconsistent_denormalized_fields() is True
        procedure.save(update_denormalized_fields=False)
        procedure.refresh_from_db()
        assert procedure.has_inconsistent_denormalized_fields() is True
        assert procedure.doc_type == core_enums.TypeDocument.PLUI

    def test_update_on_save__current_perimetre_and_departements(self) -> None:
        communes = [
            CommuneFactory(nom="Aix-en-Provence", code_insee="13001"),
            CommuneFactory(nom="Allauch", code_insee="13002"),
            CommuneFactory(nom="Apt", code_insee="84003"),
        ]
        expected_current_perimetre = [
            {"name": "Aix-en-Provence", "inseeCode": "13001"},
            {"name": "Allauch", "inseeCode": "13002"},
            {"name": "Apt", "inseeCode": "84003"},
        ]
        expected_departements = ["13", "84"]
        procedure = ProcedureFactory(with_perimetre=True, with_perimetre__list=communes)
        procedure = core_models.Procedure.objects.get(pk=procedure.pk)
        assert procedure.current_perimetre == expected_current_perimetre
        assert procedure.departements == expected_departements

    def test_update_on_save__name(self) -> None:
        procedure = ProcedureFactory.build(for_snapshot=True, name="", project=None)
        procedure.save()
        procedure.refresh_from_db()
        assert (
            procedure.name
            == "Élaboration 1 PLU Syndicat mixte d'équipement de la commune de Beaucaire"
        )


class TestProcedureDates:
    @pytest.mark.django_db
    def test_none_quand_inexistantes(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            collectivite_porteuse=commune,
        )

        with django_assert_num_queries(2):
            procedure = core_models.Procedure.objects.prefetch_related(
                "event_set"
            ).first()

            assert procedure.date_approbation is None
            assert procedure.date_prescription is None
            assert procedure.date_publication_perimetre is None
            assert procedure.date_arret_projet is None
            assert procedure.date_fin_echeance is None

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    @pytest.mark.parametrize(
        ("category", "date_attribute"),
        [
            (core_enums.EventCategory.APPROBATION, "date_approbation"),
            (core_enums.EventCategory.PRESCRIPTION, "date_prescription"),
            (
                core_enums.EventCategory.PUBLICATION_PERIMETRE,
                "date_publication_perimetre",
            ),
            (core_enums.EventCategory.ARRET_DE_PROJET, "date_arret_projet"),
            (core_enums.EventCategory.FIN_ECHEANCE, "date_fin_echeance"),
        ],
    )
    def test_retourne_plus_recent(
        self,
        category: core_enums.EventCategory,
        date_attribute: str,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            collectivite_porteuse=commune,
        )
        now = timezone.now()
        for dates in (
            now - timedelta(days=2 * 365),
            now,
            now - timedelta(days=365),
        ):
            EventFactory(
                procedure=procedure, event_type__category=category, date_evenement=dates
            )

        event_prefetch = models.Prefetch(
            "event_set",
            core_models.Event.objects.select_related("event_type"),
        )

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                event_prefetch
            ).first()

            assert getattr(procedure_with_events, date_attribute) == now

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    @pytest.mark.parametrize(
        ("category", "date_attribute"),
        [
            (core_enums.EventCategory.APPROBATION, "date_approbation"),
            (core_enums.EventCategory.PRESCRIPTION, "date_prescription"),
            (
                core_enums.EventCategory.PUBLICATION_PERIMETRE,
                "date_publication_perimetre",
            ),
            (core_enums.EventCategory.ARRET_DE_PROJET, "date_arret_projet"),
            (core_enums.EventCategory.FIN_ECHEANCE, "date_fin_echeance"),
        ],
    )
    def test_ignore_event_pas_valid(
        self,
        category: core_enums.EventCategory,
        date_attribute: str,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            collectivite_porteuse=commune,
        )
        EventFactory(
            procedure=procedure,
            event_type__category=category,
            date_evenement=timezone.now(),
            is_valid=False,
        )

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                "event_set"
            ).first()

            assert getattr(procedure_with_events, date_attribute) is None

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("category", "date_attribute"),
        [
            (core_enums.EventCategory.APPROBATION, "date_approbation"),
            (core_enums.EventCategory.PRESCRIPTION, "date_prescription"),
            (
                core_enums.EventCategory.PUBLICATION_PERIMETRE,
                "date_publication_perimetre",
            ),
            (core_enums.EventCategory.ARRET_DE_PROJET, "date_arret_projet"),
        ],
    )
    def test_ignore_event_apres(
        self,
        category: core_enums.EventCategory,
        date_attribute: str,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        """Ignore les événements après la date fournie, sauf pour les dates de fin d'échéance qui doivent toujours être récupérées."""
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            collectivite_porteuse=commune,
        )
        now = timezone.now()
        date_fin_echeance = now - timedelta(days=2 * 365)  # 2022-12-01
        EventFactory(
            procedure=procedure,
            event_type__category=category,
            date_evenement=date_fin_echeance,
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.FIN_ECHEANCE,
            date_evenement=date_fin_echeance,
        )

        event_prefetch = models.Prefetch(
            "event_set",
            core_models.Event.objects.select_related("event_type"),
        )

        with django_assert_num_queries(2):
            procedure_with_events = (
                core_models.Procedure.objects.with_date_pivot(
                    date_fin_echeance - timedelta(days=2)
                )
                .prefetch_related(event_prefetch)
                .first()
            )
            assert getattr(procedure_with_events, date_attribute) is None
            assert procedure_with_events.date_fin_echeance == date_fin_echeance

        with django_assert_num_queries(2):
            procedure_with_events = (
                core_models.Procedure.objects.with_date_pivot(
                    date_fin_echeance - timedelta(days=1)
                )
                .prefetch_related(event_prefetch)
                .first()
            )
            assert getattr(procedure_with_events, date_attribute) is None
            assert procedure_with_events.date_fin_echeance == date_fin_echeance

        with django_assert_num_queries(2):
            procedure_with_events = (
                core_models.Procedure.objects.with_date_pivot(date_fin_echeance)
                .prefetch_related(event_prefetch)
                .first()
            )
            assert getattr(procedure_with_events, date_attribute) == date_fin_echeance
            assert procedure_with_events.date_fin_echeance == date_fin_echeance


class TestProcedureTypeDocument:
    @pytest.mark.django_db
    def test_compute_doc_type(
        self,
        subtests: pytest.Subtests,
    ) -> None:
        procedure = ProcedureFactory(
            vaut_PDM=True, base_doc_type=core_enums.BaseDocumentType.PLU
        )
        assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLU

        procedure = ProcedureFactory(
            vaut_PLH=True, base_doc_type=core_enums.BaseDocumentType.PLU
        )
        assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLU

        procedure = ProcedureFactory(
            vaut_PLH=True, vaut_PDM=True, base_doc_type=core_enums.BaseDocumentType.PLU
        )
        assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLU

        # PLUi
        communes = [
            CommuneFactory(code_insee="30188"),
            CommuneFactory(code_insee="30189"),
        ]
        collectivite_porteuse = CollectiviteFactory(with_members=communes)
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PDM=True,
            cached_perimetre=communes,
            collectivite_porteuse=collectivite_porteuse,
        )
        assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLUIM

        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PLH=True,
            cached_perimetre=communes,
            collectivite_porteuse=collectivite_porteuse,
        )
        assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLUIH

        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PLH=True,
            vaut_PDM=True,
            cached_perimetre=communes,
            collectivite_porteuse=collectivite_porteuse,
        )
        assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLUIHM

        procedure = ProcedureFactory(
            vaut_PLH=True, base_doc_type=core_enums.BaseDocumentType.POS
        )
        assert procedure.dynamic_doc_type == core_enums.TypeDocument.POS

        for doc_type in core_enums.BaseDocumentType.values:
            with subtests.test(doc_type, doc_type=doc_type):
                procedure = ProcedureFactory(base_doc_type=doc_type)
                assert procedure.dynamic_doc_type == doc_type

        with pytest.raises(
            ValueError,
            match=r"'destination-unknown' is not a valid TypeDocument",
        ):
            ProcedureFactory(vaut_PLH=True, base_doc_type="destination-unknown")

    @pytest.mark.django_db
    def test_non_plu_like(self) -> None:
        assert (
            ProcedureFactory(
                base_doc_type=core_enums.BaseDocumentType.CC
            ).dynamic_doc_type
            == core_enums.BaseDocumentType.CC
        )
        assert (
            ProcedureFactory(
                base_doc_type=core_enums.BaseDocumentType.SCOT
            ).dynamic_doc_type
            == core_enums.BaseDocumentType.SCOT
        )
        assert (
            ProcedureFactory(
                base_doc_type=core_enums.BaseDocumentType.SD
            ).dynamic_doc_type
            == core_enums.BaseDocumentType.SD
        )

    @pytest.mark.django_db
    def test_plui(
        self,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune_a = CommuneFactory()
        commune_b = CommuneFactory()

        procedure = ProcedureFactory(
            collectivite_porteuse=commune_a,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune_a, commune_b],
        )

        with django_assert_num_queries(1):
            procedure = core_models.Procedure.objects.get(id=procedure.id)
            assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLUI

    @pytest.mark.django_db
    def test_pluih(
        self,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune_a = CommuneFactory()
        commune_b = CommuneFactory()

        procedure = ProcedureFactory(
            collectivite_porteuse=commune_a,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PLH=True,
            with_perimetre=True,
            with_perimetre__list=[commune_a, commune_b],
        )

        with django_assert_num_queries(1):
            procedure = core_models.Procedure.objects.get(id=procedure.id)
            assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLUIH

    @pytest.mark.django_db
    def test_pluim(
        self,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune_a = CommuneFactory()
        commune_b = CommuneFactory()

        procedure = ProcedureFactory(
            collectivite_porteuse=commune_a,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PDM=True,
            with_perimetre=True,
            with_perimetre__list=[commune_a, commune_b],
        )

        with django_assert_num_queries(1):
            procedure = core_models.Procedure.objects.get(id=procedure.id)
            assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLUIM

    @pytest.mark.django_db
    def test_pluihm(
        self,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune_a = CommuneFactory()
        commune_b = CommuneFactory()

        procedure = ProcedureFactory(
            collectivite_porteuse=commune_a,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PLH=True,
            vaut_PDM=True,
            with_perimetre=True,
            with_perimetre__list=[commune_a, commune_b],
        )

        with django_assert_num_queries(1):
            procedure = core_models.Procedure.objects.get(id=procedure.id)
            assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLUIHM

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("vaut_PDM", "vaut_PLH", "expected_doc_type"),
        [
            (False, False, core_enums.TypeDocument.PLUIS),
            (False, True, core_enums.TypeDocument.PLUISH),
            (True, False, core_enums.TypeDocument.PLUISM),
            (True, True, core_enums.TypeDocument.PLUISHM),
        ],
    )
    def test_dynamic_doc_type_for_procedure_sectorielle(
        self,
        vaut_PDM: bool,
        vaut_PLH: bool,
        expected_doc_type: core_enums.TypeDocument,
    ) -> None:
        commune_a = CommuneFactory(code_insee="30133")
        commune_b = CommuneFactory(code_insee="30134")
        collectivite = CollectiviteFactory(
            with_members=True,
            with_members__list=[
                commune_a,
                commune_b,
                CommuneFactory(code_insee="30135"),
            ],
        )
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PDM=vaut_PDM,
            vaut_PLH=vaut_PLH,
            collectivite_porteuse=collectivite,
            with_perimetre=True,
            with_perimetre__list=[commune_a, commune_b],
        )
        procedure = core_models.Procedure.objects.get(id=procedure.id)
        assert procedure.dynamic_doc_type == expected_doc_type

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("vaut_PDM", "vaut_PLH"),
        [
            (False, False),
            (False, True),
            (True, False),
            (True, True),
        ],
    )
    def test_dynamic_doc_type__ignored_plu_variation(
        self,
        vaut_PDM: bool,
        vaut_PLH: bool,
    ) -> None:
        commune_a = CommuneFactory()
        collectivite = CollectiviteFactory(
            with_members=True,
            with_members__list=[
                commune_a,
            ],
        )
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            vaut_PDM=vaut_PDM,
            vaut_PLH=vaut_PLH,
            collectivite_porteuse=collectivite,
            with_perimetre=True,
            with_perimetre__list=[commune_a],
        )
        procedure = core_models.Procedure.objects.get(id=procedure.id)
        assert procedure.dynamic_doc_type == core_enums.TypeDocument.PLU

    def test_base_doc_type_from_dynamic_doc_type(
        self, subtests: pytest.Subtests
    ) -> None:
        non_plu_variations = [
            core_enums.TypeDocument.CC,
            core_enums.TypeDocument.SCOT,
            core_enums.TypeDocument.SD,
            core_enums.TypeDocument.POS,
        ]
        for doc_type in non_plu_variations:
            with subtests.test(doc_type, item=doc_type):
                assert core_models.Procedure.dynamic_doc_type_to_base_doc_type(
                    dynamic_doc_type=doc_type
                ) == core_enums.BaseDocumentType(doc_type)

        plu_variations = [
            core_enums.TypeDocument.PLU,
            core_enums.TypeDocument.PLUI,
            core_enums.TypeDocument.PLUIH,
            core_enums.TypeDocument.PLUIHM,
            core_enums.TypeDocument.PLUIM,
            core_enums.TypeDocument.PLUIS,
            core_enums.TypeDocument.PLUISH,
            core_enums.TypeDocument.PLUISHM,
            core_enums.TypeDocument.PLUISM,
        ]
        for dynamic_doc_type in plu_variations:
            with subtests.test(dynamic_doc_type, item=dynamic_doc_type):
                assert (
                    core_models.Procedure.dynamic_doc_type_to_base_doc_type(
                        dynamic_doc_type=dynamic_doc_type
                    )
                    == core_enums.BaseDocumentType.PLU
                )


class TestProcedureDelaiApprobation:
    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    @pytest.mark.parametrize(
        ("date_approbation", "date_prescription"),
        [
            (None, None),
            (timezone.now(), None),
            (None, timezone.now() - timedelta(days=31 * 12)),
        ],
    )
    def test_none_si_au_moins_une_date_absente(
        self, date_approbation: datetime | None, date_prescription: datetime | None
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        if date_approbation:
            EventFactory(
                procedure=procedure,
                event_type__category=core_enums.EventCategory.APPROBATION,
                date_evenement=date_approbation,
            )
        if date_prescription:
            EventFactory(
                procedure=procedure,
                event_type__category=core_enums.EventCategory.PRESCRIPTION,
                date_evenement=date_prescription,
            )

        procedure_with_events = core_models.Procedure.objects.get(id=procedure.id)
        assert procedure_with_events.delai_d_approbation is None

    @pytest.mark.django_db
    @freeze_time("2024-02-01")
    def test_delai_d_approbation_calcule(self) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        now = timezone.now()
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            date_evenement=now - timedelta(days=31),
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            date_evenement=now,
        )

        procedure_with_events = core_models.Procedure.objects.get(id=procedure.id)
        assert procedure_with_events.delai_d_approbation == 31


class TestProcedureSort:
    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_approuvee_plus_recemment(self) -> None:
        commune = CommuneFactory()
        procedure_recente = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        EventFactory(
            procedure=procedure_recente,
            event_type__category=core_enums.EventCategory.APPROBATION,
            date_evenement=timezone.now(),
        )

        procedure_vieille = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        EventFactory(
            procedure=procedure_vieille,
            event_type__category=core_enums.EventCategory.APPROBATION,
            date_evenement=timezone.now() - timedelta(days=365),
        )

        procedure_recent_with_events = core_models.Procedure.objects.get(
            id=procedure_recente.id
        )
        procedure_vieille_with_events = core_models.Procedure.objects.get(
            id=procedure_vieille.id
        )
        assert procedure_vieille_with_events < procedure_recent_with_events

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_prescrite_plus_recemment(self) -> None:
        commune = CommuneFactory()
        procedure_recente = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        EventFactory(
            procedure=procedure_recente,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            date_evenement=timezone.now(),
        )

        procedure_vieille = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        EventFactory(
            procedure=procedure_vieille,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            date_evenement=timezone.now() - timedelta(days=365),
        )

        procedure_recent_with_events = core_models.Procedure.objects.get(
            id=procedure_recente.id
        )
        procedure_vieille_with_events = core_models.Procedure.objects.get(
            id=procedure_vieille.id
        )
        assert procedure_vieille_with_events < procedure_recent_with_events

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_date_approbation_priorite_quand_date_entremelees(self) -> None:
        commune = CommuneFactory()
        procedure_recente = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        now = timezone.now()
        EventFactory(
            procedure=procedure_recente,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            date_evenement=now - timedelta(days=25 * 365),
        )
        EventFactory(
            procedure=procedure_recente,
            event_type__category=core_enums.EventCategory.APPROBATION,
            date_evenement=now,
        )

        procedure_vieille = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        EventFactory(
            procedure=procedure_vieille,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            date_evenement=now - timedelta(days=365),
        )
        EventFactory(
            procedure=procedure_vieille,
            event_type__category=core_enums.EventCategory.APPROBATION,
            date_evenement=now - timedelta(days=364),
        )

        procedure_recent_with_events = core_models.Procedure.objects.get(
            id=procedure_recente.id
        )
        procedure_vieille_with_events = core_models.Procedure.objects.get(
            id=procedure_vieille.id
        )
        assert procedure_vieille_with_events < procedure_recent_with_events

    @pytest.mark.xfail(
        reason="created_at utilise le timestamp de la transaction, pas du statement"
    )
    @pytest.mark.django_db
    def test_sans_prescription_utilise_date_creation(self) -> None:
        commune = CommuneFactory()
        procedure_vieille = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        procedure_recente = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )

        procedure_recent_with_events = core_models.Procedure.objects.get(
            id=procedure_recente.id
        )
        procedure_vieille_with_events = core_models.Procedure.objects.get(
            id=procedure_vieille.id
        )

        assert procedure_vieille_with_events < procedure_recent_with_events
        assert not procedure_vieille_with_events > procedure_recent_with_events


class TestProcedureStatut:
    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_principale_opposable(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        event = EventFactory(
            procedure=procedure,
            event_type__name="Délibération d'approbation",
            event_type__category=core_enums.EventCategory.APPROBATION,
            date_evenement=timezone.now(),
        )

        assert event.category == core_models.EventCategory.APPROUVE
        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                )
            ).get(id=procedure.id)

            assert procedure_with_events.dernier_event_impactant == event
            assert procedure_with_events.statut == core_models.EventCategory.APPROUVE

    @pytest.mark.django_db
    @freeze_time("2004-12-01")
    @pytest.mark.parametrize("is_approuve", [True, False])
    def test_sd_est_toujours_caduc(
        self, is_approuve: bool, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        """https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000028809968/2015-08-09."""
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.SD, collectivite_porteuse=commune
        )
        if is_approuve:
            event = EventFactory(
                procedure=procedure,
                event_type__category=core_enums.EventCategory.APPROBATION,
                event_type__name="Délibération d'approbation",
                date_evenement=timezone.now(),
            )
            assert event.category == core_models.EventCategory.APPROUVE

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                "event_set"
            ).get(id=procedure.id)

            assert procedure_with_events.statut == core_models.EventCategory.CADUC

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    @pytest.mark.parametrize(
        ("annee_limite", "statut"),
        [
            (
                timedelta(days=5 * 365 + 15),
                core_models.EventCategory.APPROUVE,
            ),  # 2029-12-15
            (
                timedelta(days=6 * 365 + 15),
                core_models.EventCategory.CADUC,
            ),  # 2030-12-15
        ],
    )
    def test_fin_d_echeance_impacte_caducite(
        self,
        annee_limite: timedelta,
        statut: str,
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        now = timezone.now()
        EventFactory(
            procedure=procedure,
            event_type__name="Délibération d'approbation",
            event_type__category=core_enums.EventCategory.APPROBATION,
            date_evenement=now,
        )
        EventFactory(
            procedure=procedure,
            event_type__name="Fin d'échéance",
            event_type__category=core_enums.EventCategory.FIN_ECHEANCE,
            date_evenement=now + timedelta(days=6 * 365),
        )
        procedure_with_events = core_models.Procedure.objects.with_date_pivot(
            now + annee_limite
        ).get(id=procedure.id)

        assert procedure_with_events.statut == statut

    @pytest.mark.django_db
    @freeze_time("2024-12-05")
    @pytest.mark.parametrize(
        ("jour_limite", "statut"),
        [
            (timedelta(days=3), None),
            (timedelta(days=2), core_models.EventCategory.PRESCRIPTION),
            (timedelta(days=1), core_models.EventCategory.PRESCRIPTION),
            (timedelta(days=0), core_models.EventCategory.APPROUVE),
        ],
    )
    def test_ignore_event_apres(
        self,
        django_assert_num_queries: DjangoAssertNumQueries,
        jour_limite: timedelta,
        statut: core_models.EventCategory,
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        now = timezone.now()
        event_prescription = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__name="Délibération de prescription du conseil municipal ou communautaire",
            date_evenement=now - timedelta(days=2),
        )
        event_approbation = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=now,
        )

        assert event_prescription.category == core_models.EventCategory.PRESCRIPTION
        assert event_approbation.category == core_models.EventCategory.APPROUVE
        with django_assert_num_queries(2):
            procedure_with_events = (
                core_models.Procedure.objects.with_date_pivot(now - jour_limite)
                .prefetch_related(
                    models.Prefetch(
                        "event_set",
                        core_models.Event.objects.select_related("event_type"),
                    )
                )
                .get(id=procedure.id)
            )

            assert procedure_with_events.statut == statut

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("delta_jour", "statut"),
        [
            (-1, core_models.EventCategory.APPROUVE),
            (0, core_models.EventCategory.APPROUVE),
            (1, None),
        ],
    )
    def test_ignore_event_apres_aujourdhui_si_pas_de_date_fournie(
        self,
        django_assert_num_queries: DjangoAssertNumQueries,
        delta_jour: int,
        statut: core_models.EventCategory,
    ) -> None:
        today = timezone.now()

        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        event_approbation = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=today + timedelta(days=delta_jour),
        )

        assert event_approbation.category == core_models.EventCategory.APPROUVE
        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                )
            ).get(id=procedure.id)

            assert procedure_with_events.statut == statut

    @pytest.mark.django_db
    def test_principale_sans_evenement(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                "event_set"
            ).get(id=procedure.id)

            assert not procedure_with_events.dernier_event_impactant
            assert not procedure_with_events.statut

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_principale_annule(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        event = EventFactory(
            procedure=procedure,
            event_type__name="Abrogation",
            date_evenement=timezone.now(),
        )

        assert event.category == core_models.EventCategory.ANNULE
        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                )
            ).get(id=procedure.id)

            assert procedure_with_events.dernier_event_impactant == event
            assert procedure_with_events.statut == core_models.EventCategory.ANNULE

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_principale_ignore_event_invalide(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        event = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=timezone.now(),
            is_valid=False,
        )

        assert event.category is None
        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                "event_set"
            ).get(id=procedure.id)

            assert not procedure_with_events.dernier_event_impactant
            assert not procedure_with_events.statut

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_principale_carte_communale_deliberation_d_approbation_pas_opposable(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.CC, collectivite_porteuse=commune
        )
        event = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=timezone.now(),
        )

        assert event.category is None
        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                "event_set"
            ).get(id=procedure.id)

            assert not procedure_with_events.dernier_event_impactant
            assert not procedure_with_events.statut

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_secondaire_non_opposable(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure_secondaire = ProcedureFactory(
            with_parente=True,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
        )
        EventFactory(
            procedure=procedure_secondaire,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                "event_set"
            ).get(id=procedure_secondaire.id)

            assert not procedure_with_events.dernier_event_impactant
            assert not procedure_with_events.statut

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_approuvee_quand_prescription_et_approbation_meme_jour(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        event_type = EventTypeFactory(
            category=core_enums.EventCategory.PRESCRIPTION, name="Prescription"
        )
        now = timezone.now()
        prescription_inseree_avant = EventFactory(
            procedure=procedure,
            event_type=event_type,
            date_evenement=now,
        )
        approbation = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=now,
        )
        prescription_inseree_apres = EventFactory(
            procedure=procedure,
            event_type=event_type,
            date_evenement=now,
        )

        assert approbation.category == core_models.EventCategory.APPROUVE
        assert (
            prescription_inseree_avant.category
            == core_models.EventCategory.PRESCRIPTION
        )
        assert (
            prescription_inseree_apres.category
            == core_models.EventCategory.PRESCRIPTION
        )

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                )
            ).first()

            assert procedure_with_events.dernier_event_impactant == approbation
            assert procedure_with_events.statut == core_models.EventCategory.APPROUVE

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_abandon_quand_prescription_et_abandon_meme_jour(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        event_type = EventTypeFactory(
            category=core_enums.EventCategory.PRESCRIPTION, name="Prescription"
        )
        now = timezone.now()
        prescription_insere_avant = EventFactory(
            procedure=procedure, event_type=event_type, date_evenement=now
        )
        abandon = EventFactory(
            procedure=procedure, event_type__name="Abandon", date_evenement=now
        )
        prescription_insere_apres = EventFactory(
            procedure=procedure, event_type=event_type, date_evenement=now
        )

        assert abandon.category == core_models.EventCategory.ABANDON
        assert (
            prescription_insere_avant.category == core_models.EventCategory.PRESCRIPTION
        )
        assert (
            prescription_insere_apres.category == core_models.EventCategory.PRESCRIPTION
        )

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                )
            ).first()

            assert procedure_with_events.dernier_event_impactant == abandon
            assert procedure_with_events.statut == core_models.EventCategory.ABANDON

    @pytest.mark.django_db
    def test_event_sans_date_ignore(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        event = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=None,
        )

        assert event.category == core_models.EventCategory.APPROUVE
        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                "event_set"
            ).get(id=procedure.id)

            assert not procedure_with_events.dernier_event_impactant
            assert not procedure_with_events.statut


@pytest.mark.django_db
class TestProcedureComputeStatus:
    def test_secondary_returns_none(self) -> None:
        procedure = ProcedureFactory(with_parente=True)

        assert procedure.compute_status() is None

    def test_without_event_returns_en_projet(self) -> None:
        procedure = ProcedureFactory()

        assert procedure.compute_status() == core_enums.ProcedureStatusChoices.EN_PROJET

    def test_status_from_most_recent_impactful_event(self) -> None:
        now = timezone.now()
        procedure = ProcedureFactory()
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.ABANDON,
            date_evenement=now - timedelta(days=30),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now,
        )

        assert procedure.compute_status() == core_enums.ProcedureStatusChoices.OPPOSABLE

    def test_event_after_pivot_ignored(self) -> None:
        now = timezone.now()
        procedure = ProcedureFactory(date_pivot=now - timedelta(days=30))
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.ABANDON,
            date_evenement=now - timedelta(days=60),
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now,
        )

        assert procedure.compute_status() == core_enums.ProcedureStatusChoices.ABANDON

    def test_archived_event_ignored(self) -> None:
        procedure = ProcedureFactory()
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            archived=True,
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
        )

        assert procedure.compute_status() == core_enums.ProcedureStatusChoices.ANNULE

    def test_invalid_event_ignored(self) -> None:
        procedure = ProcedureFactory()
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            is_valid=False,
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
        )

        assert procedure.compute_status() == core_enums.ProcedureStatusChoices.ANNULE

    def test_event_without_type_or_type_not_impactful_ignored(self) -> None:
        procedure = ProcedureFactory()
        # Event type not set.
        EventFactory(
            procedure=procedure,
            event_type=None,
        )
        # Event type without impact.
        EventFactory(
            procedure=procedure,
            event_type__impact="",
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
        )

        assert procedure.compute_status() == core_enums.ProcedureStatusChoices.ANNULE

    def test_event_without_date_ignored(self) -> None:
        now = timezone.now()
        procedure = ProcedureFactory()
        # Events without a date (historical data) are ignored.
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=None,
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
            date_evenement=now,
        )

        assert procedure.compute_status() == core_enums.ProcedureStatusChoices.ANNULE

    def test_without_impactful_event_returns_en_cours(self) -> None:
        procedure = ProcedureFactory()
        EventFactory(
            procedure=procedure,
            event_type=None,
        )

        assert procedure.compute_status() == core_enums.ProcedureStatusChoices.EN_PROJET


@pytest.mark.django_db
class TestProcedureTemporalInfos:
    def test_date_pivot_init(self) -> None:
        p = core_models.Procedure()
        assert p.date_pivot == core_models.Procedure.get_default_date_pivot()

        now = timezone.now()
        p = core_models.Procedure(date_pivot=now + timedelta(days=2))
        assert p.date_pivot == now + timedelta(days=2)

    def test_date_pivot_property(self) -> None:
        now = timezone.now()
        p = core_models.Procedure(date_pivot=now)
        p.date_pivot += timedelta(days=3)
        assert p.date_pivot == now + timedelta(days=3)

    def test_date_pivot_is_not_persisted(self) -> None:
        now = timezone.now()
        p = ProcedureFactory(date_pivot=now - timedelta(days=3))
        assert p.date_pivot == now - timedelta(days=3)

        p = core_models.Procedure.objects.get(pk=p.pk)
        assert p.date_pivot == core_models.Procedure.get_default_date_pivot()

    def test_with_date_pivot(self) -> None:
        now = timezone.now()
        ProcedureFactory.create_batch(3)

        procedures = core_models.Procedure.objects.all()
        assert all(
            p.date_pivot == core_models.Procedure.get_default_date_pivot()
            for p in procedures
        )

        procedures = core_models.Procedure.objects.with_date_pivot(
            now - timedelta(days=3)
        )
        assert all(p.date_pivot == now - timedelta(days=3) for p in procedures)

    def test_set_date_pivot_overrides_with_date_pivot(self) -> None:
        now = timezone.now()
        ProcedureFactory()

        p = core_models.Procedure.objects.with_date_pivot(now - timedelta(days=3)).get()

        assert p.date_pivot == now - timedelta(days=3)

        p.date_pivot += timedelta(days=5)
        assert p.date_pivot == now + timedelta(days=2)

    def test_last_event(self) -> None:
        now = timezone.now()
        p = ProcedureFactory()

        middle_event = EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=2),
        )

        last_event = EventFactory(
            procedure=p,
            date_evenement=now + timedelta(days=2),
        )

        first_event = EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=5),
        )

        assert p.last_event() == middle_event

        p.date_pivot = now + timedelta(days=2)
        assert p.last_event() == last_event

        p.date_pivot = now - timedelta(days=2)
        assert p.last_event() == middle_event

        p.date_pivot = now - timedelta(days=5)
        assert p.last_event() == first_event

        p.date_pivot = now - timedelta(days=6)
        assert p.last_event() is None

    def test_last_impactful_event(self) -> None:
        now = timezone.now()
        p = ProcedureFactory()

        middle_impactful_event = EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=2),
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )

        EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=1),
        )

        last_impactful_event = EventFactory(
            procedure=p,
            date_evenement=now + timedelta(days=2),
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )

        EventFactory(
            procedure=p,
            date_evenement=now + timedelta(days=2, hours=1),
        )

        first_impactful_event = EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=5),
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )

        EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=5, hours=1),
        )

        assert p.last_impactful_event() == middle_impactful_event

        p.date_pivot = now + timedelta(days=2)
        assert p.last_impactful_event() == last_impactful_event

        p.date_pivot = now - timedelta(days=2)
        assert p.last_impactful_event() == middle_impactful_event

        p.date_pivot = now - timedelta(days=5)
        assert p.last_impactful_event() == first_impactful_event

        p.date_pivot = now - timedelta(days=6)
        assert p.last_impactful_event() is None

    def test_last_event_from_category(self) -> None:
        now = timezone.now()
        p = ProcedureFactory()

        middle_event = EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=2),
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
        )

        # Other event ignored
        EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=1),
        )

        last_event = EventFactory(
            procedure=p,
            date_evenement=now + timedelta(days=2),
            event_type__category=core_enums.EventCategory.APPROBATION,
        )

        # Impact ignored
        EventFactory(
            procedure=p,
            date_evenement=now + timedelta(days=2, hours=1),
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )

        first_event = EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=5),
            event_type__category=core_enums.EventCategory.APPROBATION,
        )

        assert (
            p.last_event_from_category(core_enums.EventCategory.PRESCRIPTION)
            == middle_event
        )
        assert (
            p.last_event_from_category(core_enums.EventCategory.APPROBATION)
            == first_event
        )
        assert (
            p.last_event_from_category(
                core_enums.EventCategory.APPROBATION, include_after_date_pivot=True
            )
            == last_event
        )
        assert (
            p.last_event_from_category(core_enums.EventCategory.ARRET_DE_PROJET) is None
        )

        p.date_pivot = now + timedelta(days=2)
        assert (
            p.last_event_from_category(core_enums.EventCategory.PRESCRIPTION)
            == middle_event
        )
        assert (
            p.last_event_from_category(core_enums.EventCategory.APPROBATION)
            == last_event
        )
        assert (
            p.last_event_from_category(
                core_enums.EventCategory.APPROBATION, include_after_date_pivot=True
            )
            == last_event
        )
        assert (
            p.last_event_from_category(core_enums.EventCategory.ARRET_DE_PROJET) is None
        )

        p.date_pivot = now - timedelta(days=5)
        assert p.last_event_from_category(core_enums.EventCategory.PRESCRIPTION) is None
        assert (
            p.last_event_from_category(core_enums.EventCategory.APPROBATION)
            == first_event
        )
        assert (
            p.last_event_from_category(
                core_enums.EventCategory.APPROBATION, include_after_date_pivot=True
            )
            == last_event
        )
        assert (
            p.last_event_from_category(core_enums.EventCategory.ARRET_DE_PROJET) is None
        )

        p.date_pivot = now - timedelta(days=6)
        assert (
            p.last_event_from_category(
                core_enums.EventCategory.PRESCRIPTION, include_after_date_pivot=True
            )
            == middle_event
        )
        assert p.last_event_from_category(core_enums.EventCategory.APPROBATION) is None
        assert (
            p.last_event_from_category(
                core_enums.EventCategory.APPROBATION, include_after_date_pivot=True
            )
            == last_event
        )
        assert (
            p.last_event_from_category(core_enums.EventCategory.ARRET_DE_PROJET) is None
        )

    def test_compute_status(self) -> None:
        now = timezone.now()
        p = ProcedureFactory()

        EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=2),
            event_type__impact=core_enums.ProcedureStatusChoices.APPROUVE,
        )

        EventFactory(
            procedure=p,
            date_evenement=now + timedelta(days=2),
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )

        EventFactory(
            procedure=p,
            date_evenement=now - timedelta(days=5),
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )

        assert p.compute_status() == core_enums.ProcedureStatusChoices.APPROUVE

        p.date_pivot = now + timedelta(days=2)
        assert p.compute_status() == core_enums.ProcedureStatusChoices.OPPOSABLE

        p.date_pivot = now - timedelta(days=2)
        assert p.compute_status() == core_enums.ProcedureStatusChoices.APPROUVE

        p.date_pivot = now - timedelta(days=5)
        assert p.compute_status() == core_enums.ProcedureStatusChoices.EN_COURS

        p.date_pivot = now - timedelta(days=6)
        assert p.compute_status() == core_enums.ProcedureStatusChoices.EN_PROJET


class TestProcedureEnCours:
    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    @pytest.mark.parametrize(
        ("category", "event_type", "event_category", "expected_en_cours"),
        [
            (
                core_enums.EventCategory.PRESCRIPTION,
                "Prescription",
                core_models.EventCategory.PRESCRIPTION,
                True,
            ),
            (
                core_enums.EventCategory.PUBLICATION_PERIMETRE,
                "Publication périmètre",
                core_models.EventCategory.PUBLICATION_PERIMETRE,
                True,
            ),
            (
                core_enums.EventCategory.APPROBATION,
                "Délibération d'approbation",
                core_models.EventCategory.APPROUVE,
                False,
            ),
        ],
    )
    def test_categories_considerees_en_cours(
        self,
        category: core_enums.EventCategory,
        event_type: str,
        event_category: core_models.EventCategory,
        expected_en_cours: bool,
        django_assert_num_queries: DjangoAssertNumQueries,
    ) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU, collectivite_porteuse=commune
        )
        event = EventFactory(
            procedure=procedure,
            event_type__category=category,
            event_type__name=event_type,
            date_evenement=timezone.now(),
        )

        assert event.category == event_category
        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                )
            ).get(id=procedure.id)

            assert procedure_with_events.dernier_event_impactant == event
            assert procedure_with_events.statut == event_category
            assert procedure_with_events.is_en_cours == expected_en_cours

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_abrogation_jamais_en_cours(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            type="Abrogation",
            collectivite_porteuse=commune,
        )
        event = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__name="Prescription",
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                )
            ).get(id=procedure.id)

            assert procedure_with_events.dernier_event_impactant == event
            assert (
                procedure_with_events.statut == core_models.EventCategory.PRESCRIPTION
            )
            assert not procedure_with_events.is_en_cours

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_pos_jamais_en_cours(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.POS, collectivite_porteuse=commune
        )
        event = EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__name="Prescription",
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(2):
            procedure_with_events = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                )
            ).get(id=procedure.id)

            assert procedure_with_events.dernier_event_impactant == event
            assert (
                procedure_with_events.statut == core_models.EventCategory.PRESCRIPTION
            )
            assert not procedure_with_events.is_en_cours


@pytest.mark.django_db
class TestProcedureClean:
    def test_principale_avec_status_en_cours(self) -> None:
        procedure = ProcedureFactory(status=core_enums.ProcedureStatusChoices.EN_COURS)

        assert procedure.status == core_enums.ProcedureStatusChoices.EN_COURS

    def test_secondaire_avec_status_null(self) -> None:
        procedure = ProcedureFactory(with_parente=True, status=None)

        assert procedure.status is None

    def test_main_procedure_without_status_gets_en_projet_default(self) -> None:
        procedure = ProcedureFactory(status=None, parente=None)

        assert procedure.status == core_enums.ProcedureStatusChoices.EN_PROJET

    def test_secondaire_avec_status_en_cours(self) -> None:
        with pytest.raises(ValidationError) as error:
            ProcedureFactory(
                with_parente=True, status=core_enums.ProcedureStatusChoices.EN_COURS
            )

        assert error.value.messages == [
            'A secondary procedure must not have a "status".'
        ]


@pytest.mark.django_db
class TestProcedureManagers:
    def test_base_manager(self, subtests: pytest.Subtests) -> None:
        ProcedureFactory()
        to_be_removed_fields = [
            "test",
            "testing",
            "doc_type_code",
            "is_sudocuh_scot",
            "previous_opposable_procedures_ids_id",
            "type_code",
            "initial_perimetre",
        ]
        heavy_fields = [
            "current_perimetre",
            "comment_dgd",
            "volet_qualitatif",
        ]

        procedure = core_models.Procedure.objects.earliest("id")
        for item in [*to_be_removed_fields, *heavy_fields]:
            with subtests.test(item, item=item):
                assert item not in procedure.__dict__

    @pytest.mark.django_db
    def test_full_objects_manager(self, subtests: pytest.Subtests) -> None:
        ProcedureFactory()
        to_be_removed_fields = [
            "test",
            "testing",
            "doc_type_code",
            "is_sudocuh_scot",
            "previous_opposable_procedures_ids_id",
            "type_code",
            "initial_perimetre",
        ]
        heavy_fields = [
            "current_perimetre",
            "comment_dgd",
            "volet_qualitatif",
        ]

        procedure = core_models.Procedure.full_objects.earliest("id")
        for item in [*to_be_removed_fields, *heavy_fields]:
            with subtests.test(item, item=item):
                assert item in procedure.__dict__


@pytest.mark.django_db
class TestEvent:
    @pytest.mark.parametrize(
        ("base_doc_type", "type_event", "category"),
        [
            ("PLU", "lol", None),
            (
                "PLU",
                "Délibération de prescription du conseil municipal ou communautaire",
                "prescription",
            ),
            ("CC", "Délibération d'approbation", None),
        ],
    )
    def test_event_category(
        self, base_doc_type: str, type_event: str, category: core_models.EventCategory
    ) -> None:
        procedure = core_models.Procedure(base_doc_type=base_doc_type)
        assert (
            core_models.Event(procedure=procedure, type=type_event).category == category
        )

    def test_is_sudocuh(self) -> None:
        assert EventFactory.build(from_sudocuh=12).is_sudocuh
        assert not EventFactory.build(from_sudocuh=None).is_sudocuh

    def test_name(self) -> None:
        assert (
            EventFactory.build(type="e_type", from_sudocuh=None, event_type=None).name
            == "e_type"
        )
        assert (
            EventFactory.build(type="e_type", from_sudocuh=12, event_type=None).name
            == "e_type"
        )
        assert (
            EventFactory.build(
                type="e_type",
                from_sudocuh=None,
                event_type__name="et_name",
                event_type__sudocuh_name="",
            ).name
            == "et_name"
        )
        assert (
            EventFactory.build(
                type="e_type",
                from_sudocuh=None,
                event_type__name="et_name",
                event_type__sudocuh_name="et_sudocuh_name",
            ).name
            == "et_name"
        )
        assert (
            EventFactory.build(
                type="e_type",
                from_sudocuh=12,
                event_type__name="et_name",
                event_type__sudocuh_name="",
            ).name
            == "et_name"
        )
        assert (
            EventFactory.build(
                type="e_type",
                from_sudocuh=12,
                event_type__name="et_name",
                event_type__sudocuh_name="et_sudocuh_name",
            ).name
            == "et_sudocuh_name"
        )

    def test_attachement_path(self) -> None:
        project = ProjectFactory(id="00000000-0000-0000-1111-000000000000")
        e = EventFactory(
            from_sudocuh=None,
            procedure__project=project,
        )
        assert (
            e.get_attachement_path("fabb1e16-9438-46b7-a5c9-e44a2a45b1db")
            == f"00000000-0000-0000-1111-000000000000/{e.id}/fabb1e16-9438-46b7-a5c9-e44a2a45b1db"
        )

        e = EventFactory(
            from_sudocuh=13,
            procedure__project=project,
        )
        assert (
            e.get_attachement_path("fabb1e16-9438-46b7-a5c9-e44a2a45b1db")
            == "fabb1e16-9438-46b7-a5c9-e44a2a45b1db"
        )

        e = EventFactory(
            from_sudocuh=None,
            procedure__project=None,
        )
        assert (
            e.get_attachement_path("fabb1e16-9438-46b7-a5c9-e44a2a45b1db")
            == f"null/{e.id}/fabb1e16-9438-46b7-a5c9-e44a2a45b1db"
        )

    def test_is_system(self, use_system_profiles) -> None:  # noqa: ANN001, ARG002
        assert EventFactory.build(
            profile=ProfileFactory.build(user__id=settings.SYSTEM_PROFILE_IDS[0])
        ).is_system
        assert not EventFactory.build(profile=None).is_system
        assert not EventFactory.build(profile=ProfileFactory.build()).is_system

    def test_date_null(self) -> None:
        procedure = core_models.Procedure()
        assert core_models.Event(procedure=procedure).date_evenement is None

    def test_event_archived(self) -> None:
        profile = ProfileFactory()
        event = EventFactory()
        assert not event.is_archived

        event = EventFactory(archived_at=timezone.now(), archived_by=profile)
        assert event.is_archived

        with pytest.raises(ValidationError) as error:
            event = EventFactory(archived_at=timezone.now(), archived_by=None)
        assert error.value.messages == [
            "Le champ “archived_by” doit être renseigné uniquement si le champ “archived_at” est renseigné"
        ]

        with pytest.raises(ValidationError) as error:
            event = EventFactory(archived_at=None, archived_by=profile)
        assert error.value.messages == [
            "Le champ “archived_by” doit être renseigné uniquement si le champ “archived_at” est renseigné"
        ]

        event = EventFactory()
        event.archive(archived_by=profile)
        assert event.is_archived

    def test_project_id(
        self,
        django_assert_num_queries: DjangoAssertNumQueries,
        subtests: pytest.Subtests,
    ) -> None:
        factories = [
            ProcedureFactory,
            partial(ProcedureFactory, project=None),
        ]
        for factory in factories:
            with subtests.test(factory, factory=factory):
                old_procedure = ProcedureFactory(with_event=True)
                event = old_procedure.event_set.first()
                new_procedure = factory()
                event.procedure = new_procedure
                with django_assert_num_queries(1):
                    event.save()
                event.refresh_from_db()
                assert event.project_id == new_procedure.project_id

        event = EventFactory(procedure__project=None)
        event.description = "Something new"
        event.save()
        event.refresh_from_db()
        assert not event.project_id

    def test_is_relevant(self) -> None:
        filtered_events = [
            EventFactory(archived_at=None, is_valid=True, date_evenement=timezone.now())
        ]

        excluded_events = [
            EventFactory(archived=True),
            EventFactory(is_valid=False),
            EventFactory(date_evenement=None),
        ]

        events = list(core_models.Event.objects.filter_relevant())

        assert len(filtered_events) == len(events)

        for event in filtered_events:
            assert event.is_relevant
            assert event in events

        for event in excluded_events:
            assert not event.is_relevant

    def test_is_impactful(self) -> None:
        filtered_events = [
            EventFactory(
                archived_at=None,
                is_valid=True,
                date_evenement=timezone.now(),
                event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
            )
        ]

        excluded_events = [
            EventFactory(
                event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
                archived=True,
            ),
            EventFactory(
                event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
                is_valid=False,
            ),
            EventFactory(
                event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
                date_evenement=None,
            ),
            EventFactory(event_type=None),
            EventFactory(event_type__impact=""),
        ]

        events = list(core_models.Event.objects.filter_impactful())

        assert len(filtered_events) == len(events)

        for event in filtered_events:
            assert event.is_impactful
            assert event in events

        for event in excluded_events:
            assert not event.is_impactful


@pytest.mark.django_db
@pytest.mark.xfail(
    reason="The logic to compute the procedure status is in nuxt and have to be implemented in django instead"
)
class TestEventUpdate:
    def test_event_procedure_status_handler__status_update(self) -> None:
        procedure = ProcedureFactory(
            with_event=True,
            with_event__category=core_models.EventCategory.PUBLICATION_PERIMETRE,
            base_doc_type=core_enums.BaseDocumentType.CC,
        )
        procedure = core_models.Procedure.objects.get(pk=procedure.pk)
        procedure.status = procedure.statut
        assert procedure.status == core_models.EventCategory.PUBLICATION_PERIMETRE

        # Adding or updating an event triggers the `event_procedure_status_handler` sql function.
        procedure.event_set.add(*[EventFactory(type="Retrait de l'annulation totale")])
        procedure.refresh_from_db()
        assert procedure.status == "opposable"

    def test_event_procedure_status_handler__commune_procedure_update(self) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            with_event=True,
            with_event__category=core_models.EventCategory.PUBLICATION_PERIMETRE,
            base_doc_type=core_enums.BaseDocumentType.CC,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        procedure = core_models.Procedure.objects.get(pk=procedure.pk)
        procedure.status = procedure.statut
        assert not procedure.perimetre_through.first().opposable

        # Adding or updating an event triggers the `event_procedure_status_handler` sql function.
        event_type = "Retrait de l'annulation totale"
        procedure.event_set.add(*[EventFactory(type=event_type)])
        procedure.refresh_from_db()
        assert procedure.perimetre_through.first().opposable


@pytest.mark.django_db
class TestEventManagers:
    @pytest.mark.django_db
    def test_full_objects_manager(self, subtests: pytest.Subtests) -> None:
        EventFactory()
        to_be_removed_fields = [
            "code",
            "from_sudocuh_procedure_id",
        ]
        heavy_fields = [
            "description",
            "attachements",
        ]
        event = core_models.Event.full_objects.earliest("id")
        for item in [*to_be_removed_fields, *heavy_fields]:
            with subtests.test(item, item=item):
                assert item in event.__dict__

    def test_objects_manager(self, subtests: pytest.Subtests) -> None:
        EventFactory()
        to_be_removed_fields = [
            "code",
            "from_sudocuh_procedure_id",
        ]
        heavy_fields = [
            "description",
            "attachements",
        ]
        event = core_models.Event.objects.earliest("id")
        for item in [*to_be_removed_fields, *heavy_fields]:
            with subtests.test(item, item=item):
                assert item not in event.__dict__


@pytest.mark.django_db
class TestEventQueryset:
    def test_queryset_filter_public(self) -> None:
        expected_events = [
            EventFactory(
                visibility=core_enums.VisibilityType.PUBLIC,
                from_sudocuh=None,
                event_type__is_structuring=False,
            ),
            EventFactory(
                visibility=core_enums.VisibilityType.PUBLIC,
                from_sudocuh=12,
                event_type=None,
            ),
            EventFactory(
                visibility=core_enums.VisibilityType.PUBLIC,
                from_sudocuh=13,
                event_type__is_structuring=False,
            ),
            EventFactory(
                visibility=core_enums.VisibilityType.PUBLIC,
                from_sudocuh=14,
                event_type__is_structuring=True,
            ),
            EventFactory(
                visibility=core_enums.VisibilityType.PRIVATE,
                from_sudocuh=17,
                event_type__is_structuring=True,
            ),
        ]

        excluded_events = [
            EventFactory(
                visibility=core_enums.VisibilityType.PRIVATE,
                from_sudocuh=None,
                event_type__is_structuring=False,
            ),
            EventFactory(
                visibility=core_enums.VisibilityType.PRIVATE,
                from_sudocuh=15,
                event_type=None,
            ),
            EventFactory(
                visibility=core_enums.VisibilityType.PRIVATE,
                from_sudocuh=16,
                event_type__is_structuring=False,
            ),
        ]

        queryset = core_models.Event.objects.all()
        assert queryset.count() == 8

        ids = core_models.Event.objects.filter_public().values_list("pk", flat=True)
        assert len(ids) == 5
        for event in expected_events:
            assert event.pk in ids
            assert event.is_public

        for event in excluded_events:
            assert event.pk not in ids
            assert not event.is_public

    def test_queryset_exclude_archived(self) -> None:
        event_not_archived = EventFactory()
        EventFactory(archived=True)

        queryset = core_models.Event.objects.all()
        assert queryset.count() == 2

        queryset = core_models.Event.objects.exclude_archived()
        assert queryset.count() == 1
        event = queryset.first()
        assert event.id == event_not_archived.id

    @freeze_time("2025-01-01")
    def test_queryset_filter_impactful_filters_by_date_pivot(self) -> None:
        now = timezone.now()
        event_type = EventTypeFactory(
            name="Impactful type pivot", impact=core_enums.ProcedureStatusChoices.ANNULE
        )
        event_past = EventFactory(
            event_type=event_type, date_evenement=now - timedelta(days=20)
        )
        event_future = EventFactory(
            event_type=event_type, date_evenement=now + timedelta(days=20)
        )

        queryset = core_models.Event.objects.filter_impactful()
        assert set(queryset) == {event_past, event_future}

        queryset = core_models.Event.objects.filter_impactful(now + timedelta(days=10))
        assert list(queryset) == [event_past]

    def test_queryset_filter_impactful_excludes_non_impactful_events(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        event = EventFactory(
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
        )
        # Archived, invalid, without date, without type or type without impact: excluded.
        EventFactory(
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
            archived=True,
        )
        EventFactory(
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
            is_valid=False,
        )
        EventFactory(
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
            date_evenement=None,
        )
        EventFactory(event_type=None)
        EventFactory(
            event_type__impact="",
        )
        with django_assert_num_queries(1):
            assert list(core_models.Event.objects.filter_impactful()) == [event]

    def test_queryset_bulk_unarchive(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        event_not_archived = EventFactory(archived_at=None, archived_by=None)
        event_archived = EventFactory(archived=True)

        with django_assert_num_queries(1):
            updated = core_models.Event.objects.all().unarchive()
            assert updated == 1

        event_archived.refresh_from_db()
        assert not event_archived.is_archived

        event_not_archived.refresh_from_db()
        assert not event_not_archived.is_archived

    def test_queryset_bulk_archive(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        archived_by = ProfileFactory()
        archived_at = timezone.now()
        event_not_archived = EventFactory(archived_at=None, archived_by=None)
        event_archived = EventFactory(
            archived_at=archived_at, archived_by=ProfileFactory()
        )

        with pytest.raises(
            ValidationError, match=r"Le champ “archived_by” doit être renseigné"
        ):
            core_models.Event.objects.all().archive(archived_by=None)

        with django_assert_num_queries(1):
            updated = core_models.Event.objects.all().archive(archived_by=archived_by)
            assert updated == 1

        event_archived.refresh_from_db()
        assert event_archived.is_archived
        assert str(event_archived.archived_by.pk) != archived_by.pk
        assert event_archived.archived_at == archived_at

        event_not_archived.refresh_from_db()
        assert event_not_archived.is_archived
        assert str(event_not_archived.archived_by.pk) == archived_by.pk


class TestCommuneProceduresPrincipales:
    @pytest.mark.django_db
    def test_exclut_secondaires(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        procedure_secondaire = ProcedureFactory(
            with_parente=True,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
            parente__with_perimetre=True,
            parente__with_perimetre__list=[commune],
        )
        procedure_principale = procedure_secondaire.parente

        with django_assert_num_queries(2):
            commune = core_models.Commune.objects.get()
            assert list(commune.principal_and_active_procedures()) == [
                procedure_principale
            ]

    @pytest.mark.django_db
    def test_exclut_archivees(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        _procedure_supprimee = ProcedureFactory(
            soft_delete=True,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )

        procedure_doublon = ProcedureFactory(
            with_doublon=True,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
            doublon_cache_de__with_perimetre=True,
            doublon_cache_de__with_perimetre__list=[commune],
        )
        procedure_reelle = procedure_doublon.doublon_cache_de

        with django_assert_num_queries(2):
            commune = core_models.Commune.objects.get()
            assert list(commune.principal_and_active_procedures()) == [procedure_reelle]


@pytest.mark.django_db
class TestCommuneProcedureGetOpposablesForCommune:
    def test_unique_opposable_procedure_is_returned(self) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )
        assert core_models.CommuneProcedure.get_opposables_for_commune(commune) == [
            procedure.perimetre_through.get()
        ]

    def test_procedures_without_opposable_event_are_not_returned(self) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.EN_COURS,
        )
        ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )

        assert core_models.CommuneProcedure.get_opposables_for_commune(commune) == []

    def test_most_recent_opposable_event_wins(self) -> None:
        now = timezone.now()
        commune = CommuneFactory()
        procedure_before = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_before,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now - timedelta(days=30),
        )
        procedure_after = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_after,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now,
        )

        assert core_models.CommuneProcedure.get_opposables_for_commune(commune) == [
            procedure_after.perimetre_through.get()
        ]

    def test_plan_and_schema_are_independent(self) -> None:
        commune = CommuneFactory()
        scot = ProcedureFactory(
            base_doc_type=core_enums.TypeDocument.SCOT,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=scot,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )
        plu = ProcedureFactory(
            base_doc_type=core_enums.TypeDocument.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=plu,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )

        # The SCOT event is more recent, but plans and schemas don't compete:
        # each category keeps its own opposable procedure.
        opposables = core_models.CommuneProcedure.get_opposables_for_commune(commune)
        assert len(opposables) == 2
        assert scot.perimetre_through.get() in opposables
        assert plu.perimetre_through.get() in opposables

    def test_secondary_procedure_is_excluded(self) -> None:
        commune = CommuneFactory()
        child_procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
            with_parente=True,
            parente__with_perimetre=True,
            parente__with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=child_procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )
        parent_procedure = child_procedure.parente
        EventFactory(
            procedure=parent_procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )

        # The secondary procedure is not a candidate, whatever its events.
        opposables = core_models.CommuneProcedure.get_opposables_for_commune(commune)
        assert child_procedure.perimetre_through.get() not in opposables
        assert parent_procedure.perimetre_through.get() in opposables

    def test_archived_procedure_is_excluded(self) -> None:
        commune = CommuneFactory()
        deleted_procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
            soft_delete=True,
        )
        EventFactory(
            procedure=deleted_procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )
        procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )

        opposables = core_models.CommuneProcedure.get_opposables_for_commune(commune)
        assert deleted_procedure.perimetre_through.get() not in opposables
        assert procedure.perimetre_through.get() in opposables

    def test_last_impactful_event_not_opposable_excludes_procedure(self) -> None:
        now = timezone.now()
        commune = CommuneFactory()
        canceled_procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=canceled_procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now - timedelta(days=60),
        )
        EventFactory(
            procedure=canceled_procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.ANNULE,
            date_evenement=now,
        )
        opposable_procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=opposable_procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now - timedelta(days=30),
        )

        # The last impactful event of the cancelled procedure is not opposable,
        # so it is no longer a candidate.
        opposables = core_models.CommuneProcedure.get_opposables_for_commune(commune)
        assert canceled_procedure.perimetre_through.get() not in opposables
        assert opposable_procedure.perimetre_through.get() in opposables

    def test_archived_event_is_ignored(self) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            archived=True,
        )

        assert core_models.CommuneProcedure.get_opposables_for_commune(commune) == []

    def test_invalid_event_is_ignored(self) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            is_valid=False,
        )

        assert core_models.CommuneProcedure.get_opposables_for_commune(commune) == []

    def test_event_without_date_is_ignored(self) -> None:
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=None,
        )

        assert core_models.CommuneProcedure.get_opposables_for_commune(commune) == []

    def test_only_the_given_commune_is_considered(self) -> None:
        commune = CommuneFactory()
        other_commune = CommuneFactory()
        procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )

        other_procedure = ProcedureFactory(
            collectivite_porteuse=other_commune,
            with_perimetre=True,
            with_perimetre__list=[other_commune],
        )
        EventFactory(
            procedure=other_procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
        )

        assert core_models.CommuneProcedure.get_opposables_for_commune(commune) == [
            procedure.perimetre_through.get()
        ]
        assert core_models.CommuneProcedure.get_opposables_for_commune(
            other_commune
        ) == [other_procedure.perimetre_through.get()]

    def test_opposable_event_after_date_pivot_is_ignored(self) -> None:
        now = timezone.now()
        commune = CommuneFactory()
        procedure = ProcedureFactory(
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__impact=core_enums.ProcedureStatusChoices.OPPOSABLE,
            date_evenement=now + timedelta(days=365),
        )

        assert core_models.CommuneProcedure.get_opposables_for_commune(commune) == []


class TestCommunePlanEnCours:
    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_plus_recent_en_cours(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        event_type = EventTypeFactory(
            name="Prescription", category=core_enums.EventCategory.PRESCRIPTION
        )

        now = timezone.now()
        procedure_saisie_avant = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_saisie_avant,
            event_type=event_type,
            date_evenement=now - timedelta(days=2 * 365),
        )

        procedure_en_cours = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_en_cours, event_type=event_type, date_evenement=now
        )

        procedure_saisie_apres = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_saisie_apres,
            event_type=event_type,
            date_evenement=now - timedelta(days=365),
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures",
                models.Prefetch(
                    "procedures__event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            ).get()
            assert commune.procedures_principales_en_cours == [
                procedure_en_cours,
                procedure_saisie_apres,
                procedure_saisie_avant,
            ]
            assert commune.plan_en_cours == procedure_en_cours

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_ignore_les_procedures_non_lancees(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        procedure_en_cours = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_en_cours,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__name="Prescription",
            date_evenement=timezone.now(),
        )

        _procedure_pas_commencee = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures",
                models.Prefetch(
                    "procedures__event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            ).get()
            assert commune.procedures_principales_en_cours == [procedure_en_cours]
            assert commune.plan_en_cours == procedure_en_cours


class TestCommune:
    @pytest.mark.django_db
    def test_is_pas_nouvelle(self) -> None:
        commune = CommuneFactory()

        assert not commune.is_nouvelle

    @pytest.mark.django_db
    def test_is_nouvelle(self) -> None:
        commune_nouvelle = CommuneFactory()
        _commune_deleguee = CommuneFactory(nouvelle=commune_nouvelle)

        assert commune_nouvelle.is_nouvelle

    @pytest.mark.parametrize(
        ("plan_opposable", "plan_en_cours", "collectivite_attendue"),
        [
            (False, True, "200003333"),
            (True, False, "200004444"),
            (True, True, "200003333"),
            (False, False, "13001"),
        ],
    )
    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_collectivite_porteuse_selon_situation_plans(
        self, plan_opposable: bool, plan_en_cours: bool, collectivite_attendue: str
    ) -> None:
        commune = CommuneFactory(code_insee="13001")

        if plan_en_cours:
            collectivite = CollectiviteFactory(siren="200003333")
            procedure = ProcedureFactory(
                base_doc_type=core_enums.BaseDocumentType.PLU,
                collectivite_porteuse=collectivite,
                with_perimetre=True,
                with_perimetre__list=[commune],
            )
            EventFactory(
                procedure=procedure,
                event_type__category=core_enums.EventCategory.PRESCRIPTION,
                event_type__name="Prescription",
                date_evenement=timezone.now(),
            )

        if plan_opposable:
            collectivite = CollectiviteFactory(siren="200004444")
            procedure = ProcedureFactory(
                base_doc_type=core_enums.BaseDocumentType.PLU,
                collectivite_porteuse=collectivite,
                with_perimetre=True,
                with_perimetre__list=[commune],
            )
            EventFactory(
                procedure=procedure,
                event_type__category=core_enums.EventCategory.APPROBATION,
                event_type__name="Délibération d'approbation",
                date_evenement=timezone.now(),
            )

        commune = core_models.Commune.objects.first()
        siren_or_insee = (
            commune.collectivite_porteuse.siren
            or commune.collectivite_porteuse.code_insee
        )
        assert siren_or_insee == collectivite_attendue

    @pytest.mark.django_db
    def test_collectivite_porteuse_code_insee(self) -> None:
        commune = CommuneFactory(code_insee="13001")
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse_id="12345",
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=timezone.now(),
        )
        commune = core_models.Commune.objects.first()
        assert commune.collectivite_porteuse_code_insee == "12345"
        assert commune.collectivite_porteuse_siren == ""

        procedure.collectivite_porteuse = commune
        procedure.save()
        commune = core_models.Commune.objects.first()
        assert commune.collectivite_porteuse_code_insee == "13001"
        assert commune.collectivite_porteuse_siren == ""

        # If an ongoing procedure exist, it should come first.
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse_id="54321",
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__name="Prescription",
            date_evenement=timezone.now(),
        )
        commune = core_models.Commune.objects.first()
        assert commune.collectivite_porteuse_code_insee == "54321"
        assert commune.collectivite_porteuse_siren == ""

    @pytest.mark.django_db
    def test_collectivite_porteuse_siren(self) -> None:
        commune = CommuneFactory(code_insee="13001")
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse_id="123456789",
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=timezone.now(),
        )
        commune = core_models.Commune.objects.first()
        assert commune.collectivite_porteuse_code_insee == ""
        assert commune.collectivite_porteuse_siren == "123456789"

        procedure.collectivite_porteuse = commune
        procedure.save()
        commune = core_models.Commune.objects.first()
        assert commune.collectivite_porteuse_code_insee == "13001"
        assert commune.collectivite_porteuse_siren == ""

        # If an ongoing procedure exist, it should come first.
        procedure = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse_id="987654321",
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__name="Prescription",
            date_evenement=timezone.now(),
        )
        commune = core_models.Commune.objects.first()
        assert commune.collectivite_porteuse_code_insee == ""
        assert commune.collectivite_porteuse_siren == "987654321"


class TestCommuneOpposabilite:
    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_plus_recente_opposable(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        event_type = EventTypeFactory(
            name="Délibération d'approbation",
            category=core_enums.EventCategory.APPROBATION,
        )
        procedure_precedente_saisie_avant = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        now = timezone.now()
        EventFactory(
            procedure=procedure_precedente_saisie_avant,
            event_type=event_type,
            date_evenement=now - timedelta(days=2 * 365),
        )

        procedure_opposable = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_opposable, event_type=event_type, date_evenement=now
        )

        procedure_precedente_saisie_apres = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_precedente_saisie_apres,
            event_type=event_type,
            date_evenement=now - timedelta(days=365),
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures",
                models.Prefetch(
                    "procedures__event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            ).get()
            assert commune.procedures_principales_approuvees == [
                procedure_opposable,
                procedure_precedente_saisie_apres,
                procedure_precedente_saisie_avant,
            ]

            assert commune.plan_opposable == procedure_opposable
            assert not commune.schema_opposable

            assert commune.is_opposable(procedure_opposable)
            assert not commune.is_opposable(procedure_precedente_saisie_apres)

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_plans_et_schemas_opposable(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        event_type = EventTypeFactory(
            name="Délibération d'approbation",
            category=core_enums.EventCategory.APPROBATION,
        )

        plan_opposable = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        now = timezone.now()
        EventFactory(
            procedure=plan_opposable, event_type=event_type, date_evenement=now
        )

        schema_opposable = ProcedureFactory(
            base_doc_type=core_enums.BaseDocumentType.SCOT,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=schema_opposable,
            event_type=event_type,
            date_evenement=now - timedelta(days=1),
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures",
                models.Prefetch(
                    "procedures__event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            ).get()
            assert commune.procedures_principales_approuvees == [
                plan_opposable,
                schema_opposable,
            ]

            assert commune.plan_opposable == plan_opposable
            assert commune.schema_opposable == schema_opposable

            assert commune.is_opposable(plan_opposable)
            assert commune.is_opposable(schema_opposable)

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_opposable_sans_prescription(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        procedure_opposable = ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_opposable,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures",
                models.Prefetch(
                    "procedures__event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            ).get()
            assert commune.procedures_principales_approuvees == [procedure_opposable]

            assert commune.plan_opposable == procedure_opposable
            assert not commune.schema_opposable

            assert commune.is_opposable(procedure_opposable)

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_aucune_opposable(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        procedure_en_cours = ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_en_cours,
            event_type__category=core_enums.EventCategory.PRESCRIPTION,
            event_type__name="Délibération de prescription du conseil municipal ou communautaire",
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures",
                models.Prefetch(
                    "procedures__event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            ).get()
            assert commune.procedures_principales_approuvees == []

            assert not commune.plan_opposable
            assert not commune.schema_opposable

            assert not commune.is_opposable(procedure_en_cours)

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_abrogation_non_opposable(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        procedure_approuvee = ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            type="Abrogation",
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_approuvee,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures",
                models.Prefetch(
                    "procedures__event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            ).get()
            assert commune.procedures_principales_approuvees == []

            assert not commune.plan_opposable
            assert not commune.schema_opposable

            assert not commune.is_opposable(procedure_approuvee)

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_ignore_procedures_secondaires(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()

        procedure_secondaire = ProcedureFactory(
            with_parente=True,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
            parente__with_perimetre=True,
            parente__with_perimetre__list=[commune],
        )
        procedure_principale = procedure_secondaire.parente
        EventFactory(
            procedure=procedure_secondaire,
            event_type__category=core_enums.EventCategory.APPROBATION,
            event_type__name="Délibération d'approbation",
            date_evenement=timezone.now(),
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures", "procedures__event_set"
            ).get()
            assert commune.procedures_principales_approuvees == []

            assert not commune.plan_opposable
            assert not commune.schema_opposable

            assert not commune.is_opposable(procedure_principale)
            assert not commune.is_opposable(procedure_secondaire)

    @pytest.mark.django_db
    @freeze_time("2024-12-01")
    def test_ignore_procedures_archivees(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        event_type = EventTypeFactory(
            name="Délibération d'approbation",
            category=core_enums.EventCategory.APPROBATION,
        )

        procedure_supprimee = ProcedureFactory(
            collectivite_porteuse=commune,
            soft_delete=True,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        now = timezone.now()
        EventFactory(
            procedure=procedure_supprimee, event_type=event_type, date_evenement=now
        )

        procedure_doublon = ProcedureFactory(
            with_doublon=True,
            collectivite_porteuse=commune,
            with_perimetre=True,
            with_perimetre__list=[commune],
            doublon_cache_de__with_perimetre=True,
            doublon_cache_de__with_perimetre__list=[commune],
        )
        procedure_reelle = procedure_doublon.doublon_cache_de
        EventFactory(
            procedure=procedure_doublon, event_type=event_type, date_evenement=now
        )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                "procedures", "procedures__event_set"
            ).get()
            assert commune.procedures_principales_approuvees == []

            assert not commune.plan_opposable
            assert not commune.schema_opposable

            assert not commune.is_opposable(procedure_reelle)
            assert not commune.is_opposable(procedure_supprimee)
            assert not commune.is_opposable(procedure_doublon)

    @pytest.mark.django_db
    @freeze_time("2024-02-01")
    def test_ignore_event_apres(
        self, django_assert_num_queries: DjangoAssertNumQueries
    ) -> None:
        commune = CommuneFactory()
        event_type = EventTypeFactory(
            name="Délibération d'approbation",
            category=core_enums.EventCategory.APPROBATION,
        )

        procedure_opposable_fevrier = ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        now = timezone.now()
        EventFactory(
            procedure=procedure_opposable_fevrier,
            event_type=event_type,
            date_evenement=now,
        )

        procedure_opposable_janvier = ProcedureFactory(
            collectivite_porteuse=commune,
            base_doc_type=core_enums.BaseDocumentType.PLU,
            with_perimetre=True,
            with_perimetre__list=[commune],
        )
        EventFactory(
            procedure=procedure_opposable_janvier,
            event_type=event_type,
            date_evenement=now - timedelta(days=31),
        )

        with django_assert_num_queries(2):
            procedures = core_models.Procedure.objects.prefetch_related(
                models.Prefetch(
                    "event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            )

            assert all(
                procedure.statut == core_models.EventCategory.APPROUVE
                for procedure in procedures
            )

        with django_assert_num_queries(3):
            commune = core_models.Commune.objects.prefetch_related(
                models.Prefetch(
                    "procedures",
                    core_models.Procedure.objects.with_date_pivot(
                        now - timedelta(days=31)
                    ),
                ),
                models.Prefetch(
                    "procedures__event_set",
                    core_models.Event.objects.select_related("event_type"),
                ),
            ).get()

        with django_assert_num_queries(0):
            assert set(commune.principal_and_active_procedures()) == {
                procedure_opposable_fevrier,
                procedure_opposable_janvier,
            }
            assert commune.procedures_principales_approuvees == [
                procedure_opposable_janvier,
            ]
            assert commune.plan_opposable == procedure_opposable_janvier
            assert not commune.schema_opposable

            assert commune.is_opposable(procedure_opposable_janvier)
            assert not commune.is_opposable(procedure_opposable_fevrier)


class TestCommuneCodeEtat:
    @pytest.mark.django_db
    def test_commune_sans_plans(self) -> None:
        CommuneFactory()

        commune = core_models.Commune.objects.first()
        assert commune.code_etat_simplifie == "99"
        assert commune.code_etat_complet == "9999"

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        ("create_collectivite", "perimetre_count", "expected_code"),
        [
            (CommuneFactory, 1, core_models.CodeCompetencePerimetre.COMPETENCE_COMMUNE),
            (
                CollectiviteFactory,
                1,
                core_models.CodeCompetencePerimetre.COMPETENCE_EPCI_PROCEDURE_COMMUNALE,
            ),
            (
                CollectiviteFactory,
                2,
                core_models.CodeCompetencePerimetre.COMPETENCE_EPCI_PERIMETRE_INFERIEUR_EPCI,
            ),
            (
                CollectiviteFactory,
                3,
                core_models.CodeCompetencePerimetre.COMPETENCE_EPCI_PERIMETRE_EPCI,
            ),
        ],
    )
    def test_competence_intercommunalite_code(
        self,
        create_collectivite: Callable[[], core_models.Collectivite],
        perimetre_count: int,
        expected_code: core_models.CodeCompetencePerimetre,
    ) -> None:
        collectivite_porteuse = create_collectivite()

        if not collectivite_porteuse.is_commune:
            for _ in range(3):
                commune = CommuneFactory()
                commune.adhesions.add(collectivite_porteuse)

        core_models.MaterializedViewFlatMembership.refresh()

        procedure = ProcedureFactory(
            collectivite_porteuse=collectivite_porteuse,
            with_perimetre=True,
            with_perimetre__list=[CommuneFactory() for _ in range(perimetre_count)],
        )

        procedure = core_models.Procedure.objects.get(id=procedure.id)
        assert (
            procedure.competence_intercommunalite_code(collectivite_porteuse)
            == expected_code
        )


class TestEnums:
    def test_type_collectivite_epci(self) -> None:
        assert core_enums.TypeCollectivite.CC in core_enums.TypeCollectivite.epci()
        assert core_enums.TypeCollectivite.COM not in core_enums.TypeCollectivite.epci()


class TestEventType:
    @pytest.mark.django_db
    def test_order(self) -> None:
        cc1 = EventTypeFactory(
            document_type=core_models.EventType.DocumentType.CC, name="CC1"
        )

        assert cc1.order == 1

        cc2 = EventTypeFactory(
            document_type=core_models.EventType.DocumentType.CC, name="CC2"
        )
        assert cc2.order == 2

        plu1 = EventTypeFactory(document_type=core_models.EventType.DocumentType.PLU)
        assert plu1.order == 1


@pytest.mark.django_db
class TestCommuneProcedureDenormalizedFields:
    def test_has_inconsistent_denormalized_fields(self) -> None:
        commune = CommuneFactory(
            nom="Nîmes", code_insee="30189", type=core_enums.CommuneType.COM
        )
        procedure = ProcedureFactory()
        commune_procedure = core_models.CommuneProcedure(
            procedure=procedure,
            commune=commune,
            collectivite_type="COM",
            collectivite_code="30189",
            departement="30",
        )
        assert commune_procedure.has_inconsistent_denormalized_fields() is False

        # wrong departement
        commune_procedure = core_models.CommuneProcedure(
            procedure=procedure,
            commune=commune,
            collectivite_type="COM",
            collectivite_code="30189",
            departement="50",
        )
        assert commune_procedure.has_inconsistent_denormalized_fields() is True

        # wrong code insee
        commune_procedure = core_models.CommuneProcedure(
            procedure=procedure,
            commune=commune,
            collectivite_type="COM",
            collectivite_code="60000",
            departement="30",
        )
        assert commune_procedure.has_inconsistent_denormalized_fields() is True

        # wrong type
        commune_procedure = core_models.CommuneProcedure(
            procedure=procedure,
            commune=commune,
            collectivite_type="COMD",
            collectivite_code="30189",
            departement="30",
        )
        assert commune_procedure.has_inconsistent_denormalized_fields() is True

    def test_update_denormalized_fields(self) -> None:
        commune = CommuneFactory(
            nom="Nîmes", code_insee="30189", type=core_enums.CommuneType.COM
        )
        procedure = ProcedureFactory()
        commune_procedure = core_models.CommuneProcedure(
            procedure=procedure,
            commune=commune,
            collectivite_type="COM",
            collectivite_code="30189",
            departement="50",
        )
        assert commune_procedure.has_inconsistent_denormalized_fields() is True
        commune_procedure.update_denormalized_fields(save=False)
        assert commune_procedure.has_inconsistent_denormalized_fields() is False

        commune_procedure.save()
        commune_procedure.departement = "50"
        assert commune_procedure.has_inconsistent_denormalized_fields() is True
        commune_procedure.update_denormalized_fields(save=True)
        commune_procedure.refresh_from_db()
        assert commune_procedure.departement == "30"

    def test_update_denormalized_fields_skip_on_save(self) -> None:
        commune = CommuneFactory(
            nom="Nîmes", code_insee="30189", type=core_enums.CommuneType.COM
        )
        procedure = ProcedureFactory()
        commune_procedure = core_models.CommuneProcedure(
            procedure=procedure,
            commune=commune,
            collectivite_type="COM",
            collectivite_code="30189",
            departement="50",
        )

        assert commune_procedure.has_inconsistent_denormalized_fields() is True
        commune_procedure.save(update_denormalized_fields=False)
        commune_procedure.refresh_from_db()
        assert commune_procedure.has_inconsistent_denormalized_fields() is True
        assert commune_procedure.departement == "50"
