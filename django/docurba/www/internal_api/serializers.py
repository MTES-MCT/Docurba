# ruff: noqa: N815, RUF012
from django.db import models
from rest_framework import serializers

from docurba.core.enums import (
    CommuneType,
    ProcedureStatusChoices,
    ProcedureType,
    ProjectSharingRoleType,
    TypeDocument,
    VisibilityType,
)
from docurba.core.models import (
    Collectivite,
    Commune,
    CommuneProcedure,
    Event,
    EventType,
    Procedure,
    ProcedureTopic,
    Project,
    ProjectSharing,
    Topic,
)
from docurba.users.enums import ProfileSideType
from docurba.users.models import Profile
from docurba.utils.api.serializers import ReadOnlyModelSerializer


class BaseCollectiviteSerializer(serializers.ModelSerializer):
    codeInsee = serializers.CharField(source="code_insee")
    intitule = serializers.CharField(source="nom")
    departementCode = serializers.CharField(source="departement.code_insee")
    regionCode = serializers.CharField(source="departement.region.code_insee")
    intercommunaliteCode = serializers.SerializerMethodField()

    class Meta:
        model = Collectivite
        fields = [
            "codeInsee",
            "siren",
            "type",
            "intitule",
            "regionCode",
            "departementCode",
            "intercommunaliteCode",
        ]
        read_only_fields = fields

    def get_intercommunaliteCode(self, obj) -> str:  # noqa: ANN001, N802
        # serializer.CharField(default="") does not return the default value
        # because of the foreign key.
        # This is a workaround to avoid returning None.
        if (
            obj.is_commune
            and hasattr(obj, "commune")
            and obj.commune.intercommunalite_id
        ):
            return obj.commune.intercommunalite.siren
        return ""


class MemberSerializer(BaseCollectiviteSerializer):
    pass


class CollectiviteSerializer(BaseCollectiviteSerializer):
    membres_niveaux_inferieurs = MemberSerializer(
        source="flat_members", many=True, read_only=True
    )
    membres = MemberSerializer(
        source="collectivites_adherentes", many=True, read_only=True
    )
    groupements_niveaux_superieurs = MemberSerializer(
        source="flat_groups", many=True, read_only=True
    )
    groupements = MemberSerializer(source="adhesions", many=True, read_only=True)

    class Meta:
        model = Collectivite
        fields = [
            *BaseCollectiviteSerializer.Meta.fields,
            "membres_niveaux_inferieurs",
            "membres",
            "groupements_niveaux_superieurs",
            "groupements",
        ]
        read_only_fields = fields

    def __init__(self, *args: list, **kwargs: dict) -> None:
        super().__init__(*args, **kwargs)

        with_flat_members = self.context.get("with_flat_members", False)
        if not with_flat_members:
            self.fields.pop("membres_niveaux_inferieurs")

        with_flat_groups = self.context.get("with_flat_groups", False)
        if not with_flat_groups:
            self.fields.pop("groupements_niveaux_superieurs")

        with_groups = self.context.get("with_groups", False)
        if not with_groups:
            self.fields.pop("groupements")

        with_members = self.context.get("with_members", False)
        if not with_members:
            self.fields.pop("membres")


class CommuneSerializer(serializers.ModelSerializer):
    code = serializers.CharField(source="code_insee")
    intitule = serializers.CharField(source="nom")
    departementCode = serializers.CharField(source="departement.code_insee")
    regionCode = serializers.CharField(source="departement.region.code_insee")
    intercommunaliteCode = serializers.CharField(
        source="intercommunalite.siren", allow_blank=True, default=""
    )
    is_opposable = serializers.CharField(source="opposable", required=False)

    class Meta:
        model = Commune
        fields = [
            "code",
            "type",
            "intitule",
            "departementCode",
            "regionCode",
            "intercommunaliteCode",
            "is_opposable",
        ]
        read_only_fields = fields


class EventTypeSerializer(serializers.ModelSerializer):
    documentType = serializers.CharField(source="document_type")
    isStructuring = serializers.BooleanField(source="is_structuring")
    scopeList = serializers.JSONField(source="scope_list")
    scopeSugg = serializers.JSONField(source="scope_sugg")

    class Meta:
        model = EventType
        fields = [
            "id",
            "documentType",
            "name",
            "scopeList",
            "scopeSugg",
            "isStructuring",
        ]
        read_only_fields = fields


class ProfileSerializer(ReadOnlyModelSerializer):
    id = serializers.UUIDField(source="user_id")

    class Meta:
        model = Profile
        fields = [
            "id",
            "firstname",
            "lastname",
            "email",
            "side",
        ]


class EventAttachementSerializer(serializers.Serializer):
    id = serializers.CharField(required=True)
    name = serializers.CharField(required=True)
    type = serializers.ChoiceField(required=False, choices=["file", "link"])


class EventAttachementMixin:
    def to_representation(self, value: str) -> dict:
        result = super().to_representation(value)
        if result["attachements"]:
            for attachement in result["attachements"]:
                attachement["path"] = value.get_attachement_path(attachement["id"])
        return result


class PublicEventSerializer(EventAttachementMixin, ReadOnlyModelSerializer):
    # Read only fields
    name = serializers.CharField()
    isPublic = serializers.BooleanField(source="is_public")
    isSudocuh = serializers.BooleanField(source="is_sudocuh")
    isValid = serializers.BooleanField(source="is_valid")
    isSystem = serializers.BooleanField(source="is_system")
    eventType = EventTypeSerializer(source="event_type", read_only=True)
    procedureId = serializers.PrimaryKeyRelatedField(source="procedure", read_only=True)
    dateEvenement = serializers.DateTimeField(source="date_evenement")
    otherName = serializers.CharField(
        source="type", allow_blank=True, required=False, default=""
    )
    attachements = EventAttachementSerializer(many=True, required=False, default=list)

    class Meta:
        model = Event
        fields = [
            "id",
            "name",
            "isPublic",
            "isValid",
            "isSystem",
            "isSudocuh",
            "eventType",
            "procedureId",
            "otherName",
            "dateEvenement",
            "attachements",
        ]


def can_profile_edit_event(profile: Profile, event: Event) -> bool:
    # TODO: Add corresponding permissions and move elsewhere when restructuring permissions  # noqa: FIX002
    if event.is_sudocuh:
        return False
    return bool(
        profile.user_id == event.profile_id
        or profile.side == ProfileSideType.ETAT
        or profile.is_admin
    )


class EventSerializer(EventAttachementMixin, serializers.ModelSerializer):
    # Read only fields
    name = serializers.CharField(read_only=True)
    isPublic = serializers.BooleanField(source="is_public", read_only=True)
    isSudocuh = serializers.BooleanField(source="is_sudocuh", read_only=True)
    isValid = serializers.BooleanField(source="is_valid", read_only=True)
    isSystem = serializers.BooleanField(source="is_system", read_only=True)
    eventType = EventTypeSerializer(source="event_type", read_only=True)
    profile = ProfileSerializer(read_only=True)
    editable = serializers.SerializerMethodField()

    # Write only fields
    eventTypeId = serializers.PrimaryKeyRelatedField(
        queryset=EventType.objects.all(),
        source="event_type",
        allow_null=True,
        write_only=True,
    )

    # Write on create - Read on update (see get_fields())
    procedureId = serializers.PrimaryKeyRelatedField(source="procedure", read_only=True)

    # Read / write fields
    dateEvenement = serializers.DateTimeField(source="date_evenement")
    visibility = serializers.ChoiceField(choices=VisibilityType)
    otherName = serializers.CharField(
        source="type", allow_blank=True, required=False, default=""
    )
    attachements = EventAttachementSerializer(many=True, required=False, default=list)

    class Meta:
        model = Event
        read_only_fields = [
            "id",
            "name",
            "isPublic",
            "isValid",
            "isSudocuh",
            "isSystem",
            "eventType",
            "profile",
            "editable",
        ]
        fields = [
            *read_only_fields,
            "procedureId",
            "eventTypeId",
            "otherName",
            "dateEvenement",
            "visibility",
            "description",
            "attachements",  # TODO: Use specific endpoint for attachements # noqa: FIX002
        ]

    def get_fields(self, *args, **kwargs):  # noqa: ANN002, ANN003, ANN201
        fields = super().get_fields(*args, **kwargs)
        if "view" in self.context and self.context["view"].action == "create":
            fields["procedureId"].read_only = False
            fields["procedureId"].queryset = Procedure.objects.all()
        return fields

    def get_editable(self, event: Event) -> bool:
        if "request" in self.context:
            profile = self.context["request"].user.profile
            if profile:
                return can_profile_edit_event(profile, event)
        return False


class ProcedureEventSerializer(serializers.ModelSerializer):
    dateEvenement = serializers.DateTimeField(source="date_evenement")
    name = serializers.CharField(
        source="type", read_only=True
    )  # TODO: Use Event.name property instead when refactoring django statut  # noqa: FIX002

    class Meta:
        model = Event
        read_only_fields = [
            "id",
            "dateEvenement",
            "name",
        ]
        fields = [
            *read_only_fields,
        ]


class ProcedureTopicSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = ProcedureTopic
        fields = ["name", "comment"]
        read_only_fields = fields

    def get_name(self, obj) -> str:  # noqa: ANN001
        return obj.topic.name


class ProcedureNameSerializer(serializers.ModelSerializer):
    parentId = serializers.UUIDField(required=False, source="parente_id")
    type = serializers.ChoiceField(choices=ProcedureType)
    number = serializers.CharField(required=False, source="numero")
    docType = serializers.ChoiceField(
        required=False, choices=TypeDocument, source="doc_type"
    )
    nameComplement = serializers.CharField(required=False, source="name_complement")
    perimetreCodes = serializers.ListField(
        required=False, child=serializers.CharField()
    )
    collectiviteCode = serializers.CharField(required=False)
    customZoneName = serializers.CharField(
        required=False,
        source="custom_zone_name",
    )

    class Meta:
        model = Procedure
        fields = [
            "parentId",
            "type",
            "docType",
            "nameComplement",
            "number",
            "perimetreCodes",
            "collectiviteCode",
            "customZoneName",
        ]

    def validate_collectiviteCode(self, value: str) -> str:  # noqa: N802
        if (
            not Collectivite.objects.filter_by_code(value)
            .exclude(type__in=[CommuneType.COMD, CommuneType.COMA])
            .exists()
        ):
            raise serializers.ValidationError(
                ('The "collectivité porteuse" has not been found.',),
            )
        return value

    def validate_perimetreCodes(self, values: list) -> list:  # noqa: N802
        found_communes = Commune.objects.filter(
            code_insee__in=values, type=CommuneType.COM
        ).values_list("code_insee", flat=True)
        not_found = [code for code in values if code not in found_communes]
        if not_found:
            raise serializers.ValidationError(
                (f"Following communes have not been found: {not_found}.",),
            )
        return values

    def validate_parentId(self, value: str) -> str:  # noqa: N802
        if not Procedure.objects.filter(pk=value).exists():
            raise serializers.ValidationError(
                ("The principal procedure has not been found.",),
            )
        return value

    def validate(self, data: dict) -> dict:
        principal_procedure_required_fields = [
            "collectiviteCode",
            "perimetreCodes",
            "doc_type",
        ]
        if not data.get("parente_id") and not all(
            field in data for field in principal_procedure_required_fields
        ):
            raise serializers.ValidationError(
                (
                    f"Missing principal procedure required field. Mandatory fields are: {principal_procedure_required_fields}",
                ),
            )

        return data

    def to_representation(self, value: str) -> dict:  # noqa: ARG002
        parente_id = self.validated_data.pop("parente_id", None)
        if parente_id:
            principal_procedure = Procedure.objects.prefetch_related(
                models.Prefetch(
                    "perimetre",
                    Commune.objects.select_related(
                        "departement",
                        "departement__region",
                        "intercommunalite",
                    ).with_opposable(),
                ),
            ).get(pk=parente_id)
            collectivite_porteuse = (
                Collectivite.objects.with_communes_adherentes_count().get(
                    pk=principal_procedure.collectivite_porteuse.pk
                )
            )
            instance = Procedure(
                cached_perimetre=principal_procedure.perimetre.all(),
                collectivite_porteuse=collectivite_porteuse,
                base_doc_type=principal_procedure.base_doc_type,
                vaut_PDM=principal_procedure.vaut_PDM,
                vaut_PLH=principal_procedure.vaut_PLH,
                type=self.validated_data["type"],
                name_complement=self.validated_data.get("name_complement"),
                custom_zone_name=principal_procedure.custom_zone_name,
                numero=self.validated_data.get("numero"),
            )

        else:
            collectivite_code = self.validated_data.pop("collectiviteCode")
            perimetre_codes = self.validated_data.pop("perimetreCodes")
            doc_type = self.validated_data.pop("doc_type")
            base_doc_type = Procedure.dynamic_doc_type_to_base_doc_type(doc_type)
            vaut_PLH = doc_type in TypeDocument.plh_variations()  # noqa: N806
            vaut_PDM = doc_type in TypeDocument.pdm_variations()  # noqa: N806
            perimetre = Commune.objects.filter(
                code_insee__in=perimetre_codes,
                type=CommuneType.COM,
            )
            collectivite = (
                Collectivite.objects.filter(
                    models.Q(siren=collectivite_code)
                    | models.Q(code_insee=collectivite_code)
                )
                .exclude(type__in=[CommuneType.COMD, CommuneType.COMA])
                .with_communes_adherentes_count()
                .get()
            )
            instance = Procedure(
                cached_perimetre=perimetre,
                collectivite_porteuse=collectivite,
                base_doc_type=base_doc_type,
                vaut_PLH=vaut_PLH,
                vaut_PDM=vaut_PDM,
                **self.validated_data,
            )
        return {
            "name": instance.dynamic_name,
            "shortName": instance.short_name,
            "shortNameWithZoneName": instance.short_name_with_zone_name,
        }


class ProcedureSerializer(serializers.ModelSerializer):
    # Read only fields
    id = serializers.CharField(read_only=True)
    collectivite_porteuse = CollectiviteSerializer(read_only=True)
    topics = ProcedureTopicSerializer(
        read_only=True, many=True, source="topics_through"
    )
    perimetre = CommuneSerializer(read_only=True, many=True)
    name = serializers.CharField(read_only=True, source="dynamic_name")
    projectId = serializers.CharField(read_only=True, source="project_id")
    status = serializers.ChoiceField(
        choices=ProcedureStatusChoices,
        read_only=True,
        required=False,
        allow_blank=True,
        source="statut",
    )
    commentDGD = serializers.CharField(
        read_only=True, required=False, allow_blank=True, source="comment_dgd"
    )
    commentFromSudocuh = serializers.CharField(
        read_only=True, required=False, allow_blank=True, source="comment_from_sudocuh"
    )
    comment = serializers.CharField(
        read_only=True, required=False, allow_blank=True, source="commentaire"
    )
    createdAt = serializers.DateTimeField(read_only=True, source="created_at")
    LastUpdatedAt = serializers.DateTimeField(
        read_only=True, required=False, allow_null=True, source="last_updated_at"
    )
    lastEvent = ProcedureEventSerializer(
        read_only=True, required=False, allow_null=True, source="last_event"
    )
    lastImpactfulEvent = ProcedureEventSerializer(
        read_only=True,
        required=False,
        allow_null=True,
        source="last_impactful_event",
    )
    approvalDate = serializers.DateTimeField(
        read_only=True, source="date_approbation", allow_null=True
    )
    prescriptionDate = serializers.DateTimeField(
        read_only=True,
        source="date_prescription",
        allow_null=True,
    )
    fromSudocuhID = serializers.CharField(
        read_only=True, required=False, allow_blank=True, source="from_sudocuh"
    )
    zoneName = serializers.CharField(
        read_only=True,
        source="zone_name",
    )
    ownerId = serializers.PrimaryKeyRelatedField(source="owner", read_only=True)
    # Write only fields
    perimetreCodes = serializers.ListField(
        write_only=True,
        required=False,
        child=serializers.CharField(required=False, allow_blank=True),
    )
    collectiviteCode = serializers.CharField(
        write_only=True,
        allow_blank=True,
        required=False,
    )
    topicsList = serializers.ListField(
        required=False,
        write_only=True,
        child=serializers.CharField(),
        allow_empty=True,
    )
    otherTopicComment = serializers.CharField(
        required=False, allow_blank=True, write_only=True
    )
    nameComplement = serializers.CharField(
        required=False, allow_blank=True, write_only=True, source="name_complement"
    )
    customZoneName = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        source="custom_zone_name",
    )
    # Both
    parentId = serializers.UUIDField(
        source="parente_id", required=False, allow_null=True
    )
    docType = serializers.ChoiceField(
        choices=TypeDocument,
        source="doc_type",
        required=False,
        allow_blank=True,
    )
    startedBeforeHuwartLaw = serializers.BooleanField(
        source="started_before_huwart_law", default=False
    )
    number = serializers.CharField(required=False, allow_blank=True, source="numero")

    class Meta:
        model = Procedure
        read_only_fields = [
            "id",
            "collectivite_porteuse",
            "topics",
            "perimetre",
            "name",
            "projectId",
            "status",
            "commentDGD",
            "commentFromSudocuh",
            "comment",
            "createdAt",
            "LastUpdatedAt",
            # Events
            "lastEvent",
            "lastImpactfulEvent",
            # Dates
            "approvalDate",
            "prescriptionDate",
            "fromSudocuhID",
            "ownerId",
            "shareable",
        ]
        write_only_fields = [
            "perimetreCodes",
            "collectiviteCode",
            "topicsList",
            "otherTopicComment",
            "nameComplement",
            "customZoneName",
        ]
        fields = [
            *read_only_fields,
            *write_only_fields,
            "parentId",
            "docType",
            "startedBeforeHuwartLaw",
            "type",
            "number",
            "zoneName",
        ]
        depth = 4

    def get_topicOtherComment(self, obj) -> str | None:  # noqa: ANN001, N802
        other_comment = None
        for topic_through in obj.topics_through.all():
            if topic_through.topic.name == "other":
                other_comment = topic_through.comment

        return other_comment

    def create(self, validated_data: dict) -> Procedure:
        owner_id = self.context["request"].user.username
        # Remove these keys from `validated_data` because they are not Procedure attributes.
        topics_list = validated_data.pop("topicsList", None)
        other_topic_comment = validated_data.pop("otherTopicComment", None)
        if validated_data["type"] in ProcedureType.principal():
            doc_type = validated_data.pop("doc_type")
            collectivite_code = validated_data.pop("collectiviteCode")
            base_doc_type = Procedure.dynamic_doc_type_to_base_doc_type(doc_type)
            vaut_PLH = doc_type in TypeDocument.plh_variations()  # noqa: N806
            vaut_PDM = doc_type in TypeDocument.pdm_variations()  # noqa: N806
            collectivite = (
                Collectivite.objects.filter_by_code(collectivite_code)
                .with_communes_adherentes_count()
                .select_related(
                    "commune__intercommunalite",
                    "commune__intercommunalite__departement",
                    "commune__departement",
                    "departement",
                    "departement__region",
                )
                .exclude(type__in=[CommuneType.COMA, CommuneType.COMD])
                .get()
            )
            collectivite_porteuse = Procedure.get_collectivite_porteuse(
                collectivite=collectivite, doc_type=doc_type
            )
            perimetre_codes = validated_data.pop("perimetreCodes")
            instance_data = validated_data | {
                "base_doc_type": base_doc_type,
                "vaut_PLH": vaut_PLH,
                "vaut_PDM": vaut_PDM,
                "testing": True,
                "owner_id": owner_id,
                "collectivite_porteuse": collectivite_porteuse,
            }
        else:
            principal_procedure = (
                Procedure.objects.select_related("project", "collectivite_porteuse")
                .prefetch_related(
                    models.Prefetch(
                        "perimetre",
                        Commune.objects.select_related(
                            "departement", "departement__region"
                        ),
                    ),
                )
                .get(pk=validated_data.get("parente_id"))
            )
            instance_data = {
                "type": validated_data["type"],
                "started_before_huwart_law": validated_data.get(
                    "started_before_huwart_law", False
                ),
                "parente": principal_procedure,
                "base_doc_type": principal_procedure.base_doc_type,
                "vaut_PDM": principal_procedure.vaut_PDM,
                "vaut_PLH": principal_procedure.vaut_PLH,
                "collectivite_porteuse": principal_procedure.collectivite_porteuse,
                "testing": True,
                "owner_id": owner_id,
                "name_complement": validated_data.get("name_complement", ""),
                "numero": validated_data.get("numero", ""),
                "custom_zone_name": principal_procedure.custom_zone_name,
            }

        instance = super().create(validated_data=instance_data)

        if validated_data["type"] in ProcedureType.principal():
            perimetre_qs = Commune.objects.filter(
                code_insee__in=perimetre_codes, type=CommuneType.COM
            ).select_related("departement", "departement__region")
        else:
            perimetre_qs = principal_procedure.perimetre.select_related("departement")
        communes_procedures = [
            CommuneProcedure(
                commune=commune,
                procedure=instance,
                opposable=False,
            )
            for commune in perimetre_qs
        ]
        for cp in communes_procedures:
            cp.update_denormalized_fields(save=False)
        CommuneProcedure.objects.bulk_create(communes_procedures)
        instance._cached_perimetre = perimetre_qs  # noqa: SLF001

        # Project
        if validated_data["type"] in ProcedureType.principal():
            project_collectivite = collectivite_porteuse
            if (
                collectivite.type in CommuneType
                and collectivite.commune.intercommunalite
            ):
                project_collectivite = collectivite.commune.intercommunalite

            project = Project.objects.create(
                name=f"{validated_data['type']} {doc_type}",
                doc_type=doc_type,
                region=collectivite.departement.region.code_insee,
                collectivite_id=project_collectivite.siren
                or project_collectivite.code_insee,
                collectivite_porteuse_id=collectivite_porteuse.siren
                or collectivite_porteuse.code_insee,
                test=True,  # will be deleted during the big refactoring.
                owner_id=owner_id,
                current_perimetre=instance.dynamic_current_perimetre,
            )
        else:
            project = principal_procedure.project
        instance.project_id = project.pk

        # Topics
        if topics_list:
            topics_by_name = {
                topic["name"]: topic["id"]
                for topic in Topic.objects.values("name", "id")
            }

            procedure_topics = [
                ProcedureTopic(
                    procedure_id=instance.pk,
                    topic_id=topics_by_name[topic],
                    comment=other_topic_comment if topic == "other" else "",
                )
                for topic in topics_list
            ]
            ProcedureTopic.objects.bulk_create(procedure_topics)

        # Invitations
        user_email = self.context["request"].user.email
        # There is a unique constraint on these three columns.
        invitation_exists = ProjectSharing.objects.filter(
            user_email=user_email,
            project_id=project.pk,
            role=ProjectSharingRoleType.WRITE_FRISE,
        ).exists()
        if not invitation_exists:
            ProjectSharing.objects.create(
                user_email=user_email,
                shared_by_id=owner_id,
                notified=False,
                role=ProjectSharingRoleType.WRITE_FRISE,
                archived=False,
                project_id=project.pk,
            )
        instance.save()
        # No events exists at procedure creation, so we force django to not request db for events related data (approvalDate, prescriptionDate)
        models.prefetch_related_objects(
            [instance],
            models.Prefetch("event_set", queryset=Event.objects.none()),
        )
        return instance

    def validate_collectiviteCode(self, value: str) -> str:  # noqa: N802
        if value and (
            not Collectivite.objects.filter_by_code(value)
            .exclude(type__in=[CommuneType.COMA, CommuneType.COMD])
            .exists()
        ):
            raise serializers.ValidationError("Collectivité not found")  # noqa:EM101,TRY003
        return value

    def validate_parentId(self, value: str) -> str:  # noqa: N802
        if value and (not Procedure.objects.filter(pk=value).exists()):
            raise serializers.ValidationError("Principal procedure not found.")  # noqa:EM101,TRY003
        return value

    def validate_perimetreCodes(self, values: str) -> str:  # noqa: N802
        values = [value for value in values if value != ""]
        if values:
            found_communes = Commune.objects.filter(
                code_insee__in=values, type=CommuneType.COM
            ).values_list("code_insee", flat=True)
            not_found = [code for code in values if code not in found_communes]
            if not_found:
                raise serializers.ValidationError(
                    (f"Following communes have not been found: {not_found}.",),
                )
        return values

    def validate(self, data: dict) -> dict:
        error_msg = None
        if len(data.get("perimetreCodes", [])) == 1 and data["doc_type"] in [
            "PLUi",
            "PLUiH",
            "PLUiM",
            "PLUiHM",
            "SCOT",
        ]:
            error_msg = f"{data['doc_type']} is an intermunicipality document but only one town has been selected."

        if len(data.get("perimetreCodes", [])) > 1 and data["doc_type"] in [
            "CC",
            "PLU",
        ]:
            error_msg = f"{data['doc_type']} is a municipality document but many towns have been selected."

        other_topic_comment = data.get("otherTopicComment")
        if other_topic_comment and "other" not in data.get("topicsList", []):
            error_msg = (
                "Un commentaire Autre ne peut être enregistré que pour l'objet Autre."
            )
        if "other" in data.get("topicsList", []) and not other_topic_comment:
            error_msg = (
                "Un commentaire est obligatoire car l'objet Autre a été sélectionné."
            )
        principal_procedure_required_fields = [
            "collectiviteCode",
            "perimetreCodes",
            "doc_type",
        ]
        if not data.get("parente_id"):
            if not all(field in data for field in principal_procedure_required_fields):
                error_msg = serializers.ValidationError(
                    (
                        f"Missing principal procedure required field. Mandatory fields are: {principal_procedure_required_fields}",
                    ),
                )
            if data.get("custom_zone_name") and data["doc_type"] != TypeDocument.SCOT:
                error_msg = "Custom zone names are allowed only for SCOT procedures."

        if error_msg:
            raise serializers.ValidationError(error_msg)
        return data


class PublicProcedureSerializer(ReadOnlyModelSerializer):
    id = serializers.CharField()
    approvalDate = serializers.DateTimeField(source="date_approbation", allow_null=True)
    prescriptionDate = serializers.DateTimeField(
        source="date_prescription",
        allow_null=True,
    )
    collectivite_porteuse = CollectiviteSerializer()
    docType = serializers.ChoiceField(
        choices=TypeDocument,
        source="doc_type",
        required=False,
        allow_blank=True,
    )
    fromSudocuhID = serializers.CharField(
        required=False, allow_blank=True, source="from_sudocuh"
    )
    lastEvent = ProcedureEventSerializer(
        required=False, allow_null=True, source="last_event"
    )
    lastImpactfulEvent = ProcedureEventSerializer(
        required=False,
        allow_null=True,
        source="last_impactful_event",
    )
    name = serializers.CharField(source="dynamic_name")
    parentId = serializers.UUIDField(
        source="parente_id", required=False, allow_null=True
    )
    number = serializers.CharField(allow_blank=True, source="numero")
    perimetre = CommuneSerializer(many=True)
    projectId = serializers.CharField(source="project_id")
    startedBeforeHuwartLaw = serializers.BooleanField(
        source="started_before_huwart_law", default=False
    )
    topics = ProcedureTopicSerializer(many=True, source="topics_through")

    # Both
    class Meta:
        model = Procedure
        fields = [
            "id",
            "parentId",
            # Dates
            "prescriptionDate",
            "approvalDate",
            "collectivite_porteuse",
            "docType",
            "fromSudocuhID",
            # Events
            "lastEvent",
            "lastImpactfulEvent",
            "name",
            "projectId",
            "number",
            "perimetre",
            "projectId",
            "startedBeforeHuwartLaw",
            "topics",
            "status",
            "type",
        ]
        depth = 4
