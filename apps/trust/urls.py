from django.urls import path

from . import views

app_name = "trust"

urlpatterns = [
    path("rentals/<int:pk>/review/", views.write_review, name="review"),
    path("rentals/<int:pk>/dispute/", views.open_dispute, name="dispute"),
    path("reviews/<int:pk>/edit/", views.edit_review, name="edit_review"),
    path("reviews/<int:pk>/delete/", views.delete_review, name="delete_review"),
    path("disputes/<int:pk>/evidence/", views.evidence, name="evidence"),
]
