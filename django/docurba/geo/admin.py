from django.contrib import admin

from docurba.geo import models as geo_models


@admin.register(geo_models.Zone)
class ZoneAdmin(admin.ModelAdmin):
    readonly_fields = (
        "started_at",
        "ended_at",
        "code",
        "name",
    )
    fields = (*readonly_fields,)
