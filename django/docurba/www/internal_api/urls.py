from django.urls import path
from rest_framework import routers

from docurba.www.internal_api import surveys_views, views

app_name = "internal_api"

router = routers.DefaultRouter()
router.register(r"collectivites", views.CollectiviteViewSet, basename="collectivites")
router.register(r"communes", views.CommuneViewSet, basename="communes")
router.register(r"evenements", views.EventViewSet, basename="events")
router.register(
    r"evenements-public", views.PublicEventViewSet, basename="events_public"
)
router.register(r"types-evenement", views.EventTypeViewSet, basename="event_types")
router.register(r"procedures", views.ProcedureViewSet, basename="procedures")
router.register(
    r"enquetes-validations",
    surveys_views.TerritorialAuthorityValidationViewSet,
    basename="territorial_authority_validations",
)

urlpatterns = [
    path(
        "users/user_must_update_password",
        views.UserMustUpdatePasswordView.as_view(),
        name="user_must_update_password",
    ),
    path(
        "users/password",
        views.UserPassword.as_view(),
        name="user-password",
    ),
    path(
        "procedures/compute-name",
        views.ProcedureComputeName.as_view(),
        name="procedures-compute-name",
    ),
    *router.urls,
]
