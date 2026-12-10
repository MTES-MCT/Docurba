from django.db import models


class ProjectSharingRoleType(models.TextChoices):
    WRITE_FRISE = "write_frise", "Écriture frise"
    WRITE = "write", "Écriture"
    READ = "read", "Lecture"


class EventCategory(models.TextChoices):
    PRESCRIPTION = "PRESCRIPTION", "Prescription"
    APPROBATION = "APPROBATION", "Approbation"
    PUBLICATION_PERIMETRE = "PUBLICATION_PERIMETRE", "Publication périmètre"
    ARRET_DE_PROJET = "ARRET_DE_PROJET", "Arrêt de projet"
    FIN_ECHEANCE = "FIN_ECHEANCE", "Fin d'échéance"
    PORTER_A_CONNAISSANCE = "PORTER_A_CONNAISSANCE", "Porter à connaissance"
    PORTER_A_CONNAISSANCE_COMPLEMENTAIRE = (
        "PORTER_A_CONNAISSANCE_COMPLEMENTAIRE",
        "Porter à connaissance complémentaire",
    )
    CARACTERE_EXECUTOIRE = "CARACTERE_EXECUTOIRE", "Caractère exécutoire"


class EventScope(models.TextChoices):
    PP = "pp", "Procédure principale"
    PPI = "ppi", "Procédure principale intercommunale"
    RMS = "rms", "Révision allégée ou à modalité simplifiée"
    M = "m", "Modification (antérieur loi Huwart)"
    MS = "ms", "Modification simplifiée"
    MC = "mc", "Mise en compatibilité"
    MJ = "mj", "Mise à jour"
    MLH = "mlh", "Modification (postérieur loi Huwart)"
    PPLH = "pplh", "Procédure principale (postérieur loi Huwart)"
    PPILH = "ppilh", "Procédure principale intercommunale (postérieur loi Huwart)"


class CommuneType(models.TextChoices):
    COM = "COM", "Commune"
    COMD = "COMD", "Commune déléguée"
    COMA = "COMA", "Commune associée"
    UNKWN = "UNKWN", "Inconnu"


class VisibilityType(models.TextChoices):
    PUBLIC = "public", "Publique - Visible par le grand public"
    PRIVATE = (
        "private",
        "Privé - Visible uniquement par les collaborateur·ices de la procédure",
    )


class BaseDocumentType(models.TextChoices):
    CC = "CC", "CC"
    SCOT = "SCOT", "SCoT"
    SD = "SD", "SD"
    PLU = "PLU", "PLU"
    POS = "POS", "POS"


class TypeDocument(models.TextChoices):
    CC = "CC", "CC"
    SCOT = "SCOT", "SCoT"
    SD = "SD", "SD"
    PLU = "PLU", "PLU"
    POS = "POS", "POS"

    PLUH = "PLUH", "PLUH"
    PLUM = "PLUM", "PLUM"
    PLUHM = "PLUHM", "PLUHM"

    PLUI = "PLUi", "PLUi"
    PLUIH = "PLUiH", "PLUiH"
    PLUIHM = "PLUiHM", "PLUiHM"
    PLUIM = "PLUiM", "PLUiM"

    PLUIS = "PLUiS", "PLUiS"
    PLUISH = "PLUiSH", "PLUiSH"
    PLUISHM = "PLUiSHM", "PLUiSHM"
    PLUISM = "PLUiSM", "PLUiSM"

    @classmethod
    def plu_variations(cls: models.TextChoices) -> dict:
        enums = [
            cls.PLU,
            cls.PLUH,
            cls.PLUM,
            cls.PLUHM,
            cls.PLUI,
            cls.PLUIH,
            cls.PLUIHM,
            cls.PLUIM,
            cls.PLUIS,
            cls.PLUISH,
            cls.PLUISHM,
            cls.PLUISM,
        ]
        return {member.value: member for member in cls if member in enums}

    @classmethod
    def plh_variations(cls: models.TextChoices) -> dict:
        enums = [
            cls.PLUH,
            cls.PLUHM,
            cls.PLUIH,
            cls.PLUIHM,
            cls.PLUISH,
            cls.PLUISHM,
        ]
        return {member.value: member for member in cls if member in enums}

    @classmethod
    def pdm_variations(cls: models.TextChoices) -> dict:
        enums = [
            cls.PLUM,
            cls.PLUHM,
            cls.PLUIHM,
            cls.PLUIM,
            cls.PLUISHM,
            cls.PLUISM,
        ]
        return {member.value: member for member in cls if member in enums}


class ProcedureStatusChoices(models.TextChoices):
    ANNULE = "annule", "Annulé"
    EN_COURS = "en cours", "En cours"
    CADUC = "caduc", "Caduc"
    ABANDON = "abandon", "Abandon"
    OPPOSABLE = "opposable", "Opposable"
    EN_PROJET = "en projet", "En projet"
    APPROUVE = "approuve", "Approuvé"
    ABROGE = "abroge", "Abrogé"


class ProcedureType(models.TextChoices):
    # NOTE(cms): these enums are not really pythonic as they should be in upper case
    # and without space but it's the way they are stored in the database today.
    ABROGATION = "Abrogation", "Abrogation"
    ELABORATION = "Elaboration", "Elaboration"
    MISE_A_JOUR = "Mise à jour", "Mise à jour"
    MISE_EN_COMPATIBILITE = "Mise en compatibilité", "Mise en compatibilité"
    MODIFICATION = "Modification", "Modification"
    MODIFICATION_SIMPLIFIEE = "Modification simplifiée", "Modification simplifiée"
    REVISION = "Révision", "Révision"
    REVISION_MS_RA = (
        "Révision à modalité simplifiée ou Révision allégée",
        "Révision à modalité simplifiée ou Révision allégée",
    )
    REVISION_ALLEGEE = "Révision allégée (ou RMS)", "Révision allégée (ou RMS)"
    REVISION_SIMPLIFIEE = "Révision simplifiée", "Révision simplifiée"

    @classmethod
    def principal(cls: models.TextChoices) -> dict:
        enums = [cls.ABROGATION, cls.ELABORATION, cls.REVISION]
        return {member.value: member for member in cls if member in enums}

    @classmethod
    def secondary(cls: models.TextChoices) -> dict:
        enums = [
            cls.MISE_A_JOUR,
            cls.MISE_EN_COMPATIBILITE,
            cls.MODIFICATION,
            cls.MODIFICATION_SIMPLIFIEE,
            cls.REVISION_MS_RA,
            cls.REVISION_ALLEGEE,
            cls.REVISION_SIMPLIFIEE,
        ]
        return {member.value: member for member in cls if member in enums}


class TypeCollectivite(models.TextChoices):
    COM = "COM", "Commune"
    COMD = "COMD", "Commune déléguée"
    COMA = "COMA", "Commune associée"
    CC = "CC", "Communauté de communes"
    SMF = "SMF", "Syndicat Mixte Fermé"
    SMO = "SMO", "Syndicat Mixte Ouvert"
    METRO = "METRO", "Métropole"
    CU = "CU", "Communauté Urbaine"
    PETR = "PETR", "Pôle d'Équilibre Territorial et Rural"
    MET69 = "MET69", "Métropole de Lyon"
    SIVU = "SIVU", "Syndicat Intercommunal à Vocation Unique"
    EPT = "EPT", "Établissement Public Territorial"
    CA = "CA", "Communauté d'Agglomération"
    POLEM = "POLEM", "Pôle Métropolitain"
    SIVOM = "SIVOM", "Syndicat Intercommunal à Vocation Multiple"

    @classmethod
    def epci(cls: models.TextChoices) -> dict:
        enums = [
            cls.CC,
            cls.SMF,
            cls.SMO,
            cls.METRO,
            cls.CU,
            cls.PETR,
            cls.MET69,
            cls.SIVU,
            cls.EPT,
            cls.CA,
            cls.POLEM,
            cls.SIVOM,
        ]
        return {member.value: member for member in cls if member in enums}

    @classmethod
    def epci_fiscalite_propre(cls: models.TextChoices) -> dict:
        enums = [
            cls.CC,
            cls.CA,
            cls.CU,
            cls.MET69,
            cls.METRO,
        ]
        return {member.value: member for member in cls if member in enums}

    @classmethod
    def communes(cls: models.TextChoices) -> dict:
        enums = [
            cls.COM,
            cls.COMD,
            cls.COMA,
        ]
        return {member.value: member for member in cls if member in enums}
