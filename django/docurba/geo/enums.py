from django.db import models


class ZoneType(models.TextChoices):
    COM = "COM", "Commune"
    COMA = "COMA", "Commune associée"
    COMD = "COMD", "Commune déléguée"
    ARM = "ARM", "Arrondissement municipal"


class ZoneEndingReason(models.TextChoices):
    NAME_UPDATE = "NAME_UPDATE", "Mise à jour du nom"
    CREATION = "CREATION", "Création ou défusion"
    RESTORATION = "RESTORATION", "Rétablissement (après une fusion-association)"
    REMOVAL = "REMOVAL", "Suppresion"
    SIMPLE_MERGER = "SIMPLE_MERGER", "Fusion simple"
    DELEGATION_MERGER = (
        "DELEGATION_MERGER",
        "Fusion avec délégation (création de commune nouvelle et de COMD)",
    )
    ASSOCIATION_MERGER = (
        "ASSOCIATION_MERGER",
        "Fusion avec association (création d'une COMA)",
    )
    FROM_COMA_TO_SIMPLE_MERGER = (
        "FROM_COMA_TO_MERGER",
        "Transformation de la fusion association en fusion simple",
    )
    COMD_REMOVAL = "COMD_REMOVAL", "Suppression de COMD"
    DEPARTEMENT_UPDATE = (
        "DEPARTEMENT_UPDATE",
        "Changement de code dû à un changement de département",
    )
    COUNTY_TOWN_UPDATE = (
        "COUNTY_TOWN_UPDATE",
        "Changement de code dû à un changement de chef-lieu",
    )
    FROM_COMA_TO_COMD = "FROM_COMA_TO_COMD", "Transformation de COMA en COMD"
    COMD_RESTORATION = "COMD_RESTORATION", "Rétablissement de la COMD"
    COMD_CREATION = "COMD_CREATION", "Création de COMD"


ZONE_ENDING_REASON_TO_CODE_MAPPING = {
    ZoneEndingReason.NAME_UPDATE: 10,  # ok
    ZoneEndingReason.CREATION: 20,  # ok
    ZoneEndingReason.RESTORATION: 21,  # almost ok, COMD left.
    ZoneEndingReason.REMOVAL: 30,
    ZoneEndingReason.SIMPLE_MERGER: 31,
    ZoneEndingReason.DELEGATION_MERGER: 32,  # Ok
    ZoneEndingReason.ASSOCIATION_MERGER: 33,  # ok
    ZoneEndingReason.FROM_COMA_TO_SIMPLE_MERGER: 34,
    ZoneEndingReason.COMD_REMOVAL: 35,
    ZoneEndingReason.DEPARTEMENT_UPDATE: 41,
    ZoneEndingReason.COUNTY_TOWN_UPDATE: 50,
    ZoneEndingReason.FROM_COMA_TO_COMD: 70,
    ZoneEndingReason.COMD_RESTORATION: 71,
    ZoneEndingReason.COMD_CREATION: 72,
}


class NameType(models.TextChoices):
    # 0: Pas d'article et le nom commence par une consonne sauf H muet
    NO_ARTICLE_CONSONANT = "NO_ARTICLE_CONSONANT", "charnière = DE"
    # 1: Pas d'article et le nom commence par une voyelle ou un H muet
    NO_ARTICLE_VOWEL = "NO_ARTICLE_VOWEL", "charnière = D'"
    # 2: Article = LE
    LE = "LE", "charnière = DU"
    # 2: Article = LA
    LA = "LA", "charnière = DE LA"
    # 2: Article = LES
    LES = "LES", "charnière = DES"
    # 2: Article = L'
    L = "L", "charnière = DE L'"
    # 2: Article = AUX
    AUX = "AUX", "charnière = DES"
    # 2: Article = LAS
    LAS = "LAS", "charnière = DE LAS"
    # 2: Article = LOS
    LOS = "LOS", "charnière = DE LOS"


NAME_CODE_TO_NAME_TYPE_MAPPING = {
    0: NameType.NO_ARTICLE_CONSONANT,
    1: NameType.NO_ARTICLE_VOWEL,
    2: NameType.LE,
    3: NameType.LA,
    4: NameType.LES,
    5: NameType.L,
    6: NameType.AUX,
    7: NameType.LAS,
    8: NameType.LOS,
}
