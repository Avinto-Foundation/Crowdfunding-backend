from django.urls import path
from . import views

urlpatterns = [
    path(
        "khalti/initiate/<int:donation_id>/",
        views.initiate_khalti_payment,
        name="initiate-khalti-payment",
    ),
    path(
        "khalti/verify/",
        views.verify_khalti_payment,
        name="verify-khalti-payment",
    ),
    path(
        "stripe/initiate/<int:donation_id>/",
        views.initiate_stripe_payment,
        name="initiate-stripe-payment",
    ),
    path(
        "stripe/verify/",
        views.verify_stripe_payment,
        name="verify-stripe-payment",
    ),
    path(
        "stripe/subscription/initiate/<int:recurring_id>/",
        views.initiate_stripe_subscription,
        name="initiate-stripe-subscription",
    ),
    path(
        "stripe/subscription/verify/",
        views.verify_stripe_subscription,
        name="verify_stripe_subscription",
    ),
]
