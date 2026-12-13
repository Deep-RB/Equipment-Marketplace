from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("i18n/", include("django.conf.urls.i18n")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.companies.urls")),
    path("", include("apps.machines.urls")),
    path("", include("apps.rentals.urls")),
    path("", include("apps.partnerships.urls")),
    path("", include("apps.finance.urls")),
    path("", include("apps.analytics.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.trust.urls")),
    path("", include("apps.assistant.urls")),
    path("", include("apps.panel.urls")),
    path("", include("apps.workspace.urls")),
    path("", include("apps.core.urls")),
]

if settings.DJANGO_ADMIN:
    urlpatterns.insert(0, path("django-admin/", admin.site.urls))

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVE_MEDIA:
    # Hosts without a web server in front: Django serves the public uploads itself.
    urlpatterns.append(re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}))

handler400 = "apps.core.views.bad_request"
handler403 = "apps.core.views.permission_denied"
handler404 = "apps.core.views.page_not_found"
handler500 = "apps.core.views.server_error"
