from django.urls import path

from . import views

app_name = "analytics"

urlpatterns = [
    path("impact/", views.impact_page, name="impact"),
]
