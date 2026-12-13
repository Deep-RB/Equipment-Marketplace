from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("notifications/<int:pk>/open/", views.open_notification, name="open"),
]
