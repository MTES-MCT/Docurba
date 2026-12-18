from django.db import models


class ZoneType(models.TextChoices):
    COM = "COM", "Commune"
    COMA = "COMA", "Commune associée"
    COMD = "COMD", "Commune déléguée"
    ARM = "ARM", "Arrondissement municipal"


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
