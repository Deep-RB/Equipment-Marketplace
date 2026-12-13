from django.urls import path

from apps.machines import market

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("industries/", views.industries, name="industries"),
    path("how-it-works/", views.how, name="how"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("explore/", market.explore, name="explore"),
]
