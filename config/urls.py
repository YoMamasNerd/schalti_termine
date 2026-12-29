from django.contrib import admin
from django.urls import include, path

from termine.dashboard_api import dashboard_summary

admin.site.site_header = "Schalti Termine – Verwaltung"
admin.site.site_title = "Schalti Termine"
admin.site.index_title = "Verwaltung"
admin.site.has_permission = lambda request: bool(
    request.user and request.user.is_active and request.user.is_superuser
)

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/dashboard-summary/", dashboard_summary, name="dashboard_summary"),
    path("accounts/", include("allauth.urls")),
    path("", include("termine.urls")),
]
