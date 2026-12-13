from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("payments/<int:pk>/receipt.pdf", views.receipt, name="receipt"),
    path("admin/agreements/data/", views.admin_agreements_data, name="agreements_data"),
    path("admin/payments/data/", views.admin_payments_data, name="payments_data"),
]
