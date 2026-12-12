from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("industries/", views.industries, name="industries"),
    path("how-it-works/", views.how, name="how"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    # Built in later phases (marketplace: Phase 4, accounts: Phase 1).
    path("explore/", views.coming_soon, {"page": "explore"}, name="explore"),
    path("login/", views.coming_soon, {"page": "login"}, name="login"),
    path("register/", views.coming_soon, {"page": "register"}, name="register"),
]
