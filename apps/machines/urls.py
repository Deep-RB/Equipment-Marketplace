from django.urls import path

from . import market, review, views

app_name = "machines"

urlpatterns = [
    path("machines/<int:pk>/", market.machine_detail, name="detail"),
    path("machines/<int:pk>/save/", market.toggle_saved, name="save"),
    path("owner/equipment/<int:pk>/edit/", views.edit_machine, name="edit"),
    path("owner/equipment/<int:pk>/calendar/", views.machine_calendar, name="calendar"),
    path("admin/machines/data/", review.machines_data, name="data"),
    path("admin/machines/<int:pk>/decide/", review.decide, name="decide"),
]
