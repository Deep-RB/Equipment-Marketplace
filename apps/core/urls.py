from django.contrib.sitemaps.views import sitemap
from django.urls import path
from django.views.decorators.cache import cache_page

from apps.machines import market

from . import views
from .sitemaps import SITEMAPS

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("industries/", views.industries, name="industries"),
    path("how-it-works/", views.how, name="how"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("explore/", market.explore, name="explore"),
    path("robots.txt", views.robots_txt, name="robots"),
    path("sitemap.xml", cache_page(60 * 60)(sitemap), {"sitemaps": SITEMAPS}, name="sitemap"),
    path("health/", views.health, name="health"),
    path("favicon.ico", views.favicon),
]
