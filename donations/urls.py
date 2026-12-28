from django.urls import path
from . import views

urlpatterns = [
    path("create/", views.create_donation, name="create-donation"),
    path("my/", views.my_donations, name="my-donations"),
    path("<int:pk>/receipt/", views.donation_receipt, name="donation-receipt"),
]
