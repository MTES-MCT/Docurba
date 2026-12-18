from docurba.core import models as core_models


def department_from_postcode(insee_code: str) -> core_models.Departement:
    """Extract the department from the postal code (if possible)."""
    department = ""
    if insee_code:
        if insee_code.startswith("20"):
            a_post_codes = ("200", "201", "207")
            b_post_codes = ("202", "204", "206")
            if insee_code.startswith(a_post_codes):
                department = "2A"
            elif insee_code.startswith(b_post_codes):
                department = "2B"
        elif insee_code.startswith(("97", "98")):
            department = insee_code[:3]
        else:
            department = insee_code[:2]

    return core_models.Departement.objects.get(code_insee=department)
