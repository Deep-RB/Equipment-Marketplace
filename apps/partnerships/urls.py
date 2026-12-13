from django.urls import path

from . import views

app_name = "partnerships"

urlpatterns = [
    path("machines/<int:pk>/propose/", views.propose, name="propose"),
    path("proposals/<int:pk>/", views.detail, name="detail"),
    path("proposals/<int:pk>/sent/", views.sent, name="sent"),
]
