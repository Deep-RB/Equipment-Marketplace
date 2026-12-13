from django.urls import path

from . import views

app_name = "rentals"

urlpatterns = [
    path("machines/<int:pk>/rent/", views.rent, name="rent"),
    path("requests/<int:pk>/", views.detail, name="detail"),
    path("requests/<int:pk>/sent/", views.sent, name="sent"),
    path("requests/<int:pk>/agreement.pdf", views.agreement_pdf, name="pdf"),
    path("admin/requests/data/", views.admin_data, name="data"),
]
