from django.urls import path
from . import views

urlpatterns = [
    path(
        "initiate/<int:donation_id>/",
        views.initiate_esewa_payment,
        name="initiate-esewa-payment",
    ),
    path("esewa/success/", views.esewa_success, name="esewa-success"),
]
