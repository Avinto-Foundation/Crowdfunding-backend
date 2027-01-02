from django.urls import path
from . import views
from .views import create_recurring_donation

urlpatterns = [
    path("create/", views.create_donation, name="create-donation"),
    path("preview/", views.preview_donation, name="preview-donation"),
    path("my/", views.my_donations, name="my-donations"),
    path("<int:pk>/receipt/", views.donation_receipt, name="donation-receipt"),
    path(
        "recurring/create/",
        create_recurring_donation,
        name="create-recurring-donation",
    ),
]
