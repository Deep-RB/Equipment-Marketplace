from django.urls import path

from . import review, views

app_name = "companies"

urlpatterns = [
    path("documents/<int:pk>/", views.document_file, name="document"),
    path("admin/companies/data/", review.companies_data, name="data"),
    path("admin/companies/<int:pk>/", review.company_detail, name="detail"),
    path("admin/users/data/", review.users_data, name="users_data"),
    path("admin/users/<int:pk>/active/", review.user_active, name="user_active"),
]
