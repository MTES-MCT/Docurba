from django.db import models


class TerritorialAuthorityCategory(models.TextChoices):
    MUNICIPALITY = "MUNICIPALITY", "Municipalité"
    INTERMUNICIPALITY = "INTERMUNICIPALITY", "Intermunicipalité"
    STATE = "STATE", "État"
    OTHER = "OTHER", "Autre"


class TerritorialAuthorityType(models.TextChoices):
    # Municipality
    COM = "COM", "Commune"
    COMD = "COMD", "Commune déléguée"
    COMA = "COMA", "Commune associée"

    # Intermunicipality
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
    def municipality(cls: models.TextChoices) -> dict:
        enums = [
            cls.COM,
            cls.COMD,
            cls.COMA,
        ]
        return {member.value: member for member in cls if member in enums}

    @classmethod
    def intermunicipality(cls: models.TextChoices) -> dict:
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


class UpdateSourceType(models.TextChoices):
    MANUAL = "MANUAL", "Manuel"
    BANATIC = "BANATIC", "Banatic"
