from django.utils.html import format_html


class ViewOnSiteMixin:
    # https://stackoverflow.com/a/24027298
    def view_on_site_list(self, obj) -> str:  # noqa: ANN001
        return format_html(
            "<a href='{}' target='_blank'>Voir sur le site</a>", obj.get_absolute_url()
        )

    view_on_site_list.allow_tags = True
    view_on_site_list.short_description = "Voir sur le site"
