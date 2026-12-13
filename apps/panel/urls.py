from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("admin/manage/<slug:key>/new/", views.item_form, name="item_new"),
    path("admin/manage/<slug:key>/<int:pk>/", views.item_form, name="item"),
    path("admin/manage/<slug:key>/<int:pk>/delete/", views.item_delete, name="item_delete"),
    path("admin/users/new/", views.user_new, name="user_new"),
    path("admin/users/<int:pk>/", views.user_edit, name="user"),
    path("admin/users/<int:pk>/send-link/", views.user_send_link, name="user_send_link"),
    path("admin/users/<int:pk>/delete/", views.user_delete, name="user_delete"),
    path("admin/users/<int:pk>/company/", views.company_form, name="company_form"),
]
