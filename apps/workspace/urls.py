from django.urls import path

from . import views

app_name = "workspace"

urlpatterns = [path("dashboard/", views.home, name="home")]

# /owner/…, /sme/… and /admin/… (Django's own admin lives at /django-admin/).
for space in ("owner", "sme", "admin"):
    urlpatterns += [
        path(f"{space}/", views.space_root, {"space": space}, name=f"{space}_root"),
        path(f"{space}/<slug:section>/", views.section, {"space": space}, name=space),
    ]
