from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework import status

from donations.models import Donation, RecurringDonation
from .services import (
    send_khalti_payment,
    check_khalti_payment_status,
    create_stripe_checkout_session,
    check_stripe_payment_status,
    create_stripe_subscription_session,
)

import uuid

from .email_services import send_payment_confirmation_email


@api_view(["POST"])
@permission_classes([AllowAny])
def initiate_khalti_payment(request, donation_id):

    if request.user.is_authenticated:
        donation = get_object_or_404(Donation, id=donation_id, donor=request.user)
    else:
        reference = request.data.get("transaction_reference")

        if not reference:
            return Response(
                {"error": "Transaction reference is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        donation = get_object_or_404(
            Donation,
            id=donation_id,
            donor__isnull=True,
            transaction_reference=reference,
        )

        try:
            reference = uuid.UUID(reference)
        except (ValueError, TypeError, AttributeError):
            return Response(
                {"error": "Invalid transaction reference."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    if donation.status != Donation.Status.PENDING:
        return Response(
            {"error": "Donation is not pending."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if donation.payment_method != "khalti":
        return Response(
            {"error": "Invalid payment method."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return_url = request.build_absolute_uri("/api/payments/khalti/verify/")
    website_url = request.build_absolute_uri("/")

    payment = send_khalti_payment(donation, return_url, website_url)

    if not isinstance(payment, dict):
        return Response(
            {"error": "Khalti payment failed."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if not payment.get("pidx") or not payment.get("payment_url"):
        return Response(
            {"error": "Invalid Khalti response."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    donation.khalti_pidx = payment["pidx"]
    donation.save(update_fields=["khalti_pidx"])

    return Response(
        {
            "payment_url": payment["payment_url"],
            "pidx": payment["pidx"],
        }
    )


@api_view(["GET"])
def verify_khalti_payment(request):

    pidx = request.query_params.get("pidx")

    if not pidx:
        return Response(
            {"error": "Payment ID is missing."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    donation = get_object_or_404(
        Donation,
        khalti_pidx=pidx,
        payment_method="khalti",
    )

    payment = check_khalti_payment_status(pidx)

    if not isinstance(payment, dict):
        return Response(
            {"error": "Unable to verify payment."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if payment.get("status") != "Completed":
        return Response(
            {"error": "Payment not completed."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    expected_amount = int(donation.total_payable_amount * 100)

    if payment.get("pidx") != pidx or payment.get("total_amount") != expected_amount:
        return Response(
            {"error": "Payment details mismatch."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():

        donation = Donation.objects.select_for_update().get(id=donation.id)

        if donation.status == Donation.Status.REFUND_REQUIRED:
            return Response(
                {"error": "Reward unavailable. Refund required."},
                status=status.HTTP_409_CONFLICT,
            )

        if donation.status == Donation.Status.PENDING:

            if donation.reward_tier_id:
                if not donation.reward_tier.claim_one():
                    donation.status = Donation.Status.REFUND_REQUIRED
                    donation.save(update_fields=["status"])

                    return Response(
                        {"error": "Reward unavailable. Refund required."},
                        status=status.HTTP_409_CONFLICT,
                    )

            donation.status = Donation.Status.SUCCESSFUL
            donation.save(update_fields=["status"])

            transaction.on_commit(
                lambda: send_payment_confirmation_email(donation),
                robust=True,
            )

        elif donation.status != Donation.Status.SUCCESSFUL:
            return Response(
                {"error": "Donation is not pending."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    return Response(
        {"message": "Payment confirmed."},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def initiate_stripe_payment(request, donation_id):

    donation = get_object_or_404(
        Donation,
        id=donation_id,
        donor=request.user,
    )

    if donation.status != Donation.Status.PENDING:
        return Response(
            {"error": "Donation is not pending."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if donation.payment_method != "stripe":
        return Response(
            {"error": "Invalid payment method."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    success_url = (
        request.build_absolute_uri("/api/payments/stripe/verify/")
        + "?session_id={CHECKOUT_SESSION_ID}"
    )

    cancel_url = request.build_absolute_uri("/")

    session = create_stripe_checkout_session(
        donation,
        success_url,
        cancel_url,
    )

    if session is None:
        return Response(
            {"error": "Stripe payment failed."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {
            "payment_url": session.url,
            "session_id": session.id,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
def verify_stripe_payment(request):

    session_id = request.query_params.get("session_id")

    if not session_id:
        return Response(
            {"error": "Session ID is missing."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    donation = get_object_or_404(
        Donation,
        stripe_session_id=session_id,
        payment_method="stripe",
    )

    session = check_stripe_payment_status(session_id)

    if session is None:
        return Response(
            {"error": "Unable to verify payment."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if session.livemode or session.payment_status != "paid":
        return Response(
            {"error": "Payment not completed."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    expected_amount = int(donation.stripe_amount_usd * 100)

    if (
        session.id != session_id
        or session.currency != "usd"
        or session.amount_total != expected_amount
        or session.client_reference_id != str(donation.transaction_reference)
    ):
        return Response(
            {"error": "Payment details mismatch."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():

        donation = Donation.objects.select_for_update().get(id=donation.id)

        if donation.status == Donation.Status.REFUND_REQUIRED:
            return Response(
                {"error": "Reward unavailable. Refund required."},
                status=status.HTTP_409_CONFLICT,
            )

        if donation.status == Donation.Status.PENDING:

            if donation.reward_tier_id:
                if not donation.reward_tier.claim_one():
                    donation.status = Donation.Status.REFUND_REQUIRED
                    donation.save(update_fields=["status"])

                    return Response(
                        {"error": "Reward unavailable. Refund required."},
                        status=status.HTTP_409_CONFLICT,
                    )

            donation.status = Donation.Status.SUCCESSFUL
            donation.save(update_fields=["status"])

            transaction.on_commit(
                lambda: send_payment_confirmation_email(donation),
                robust=True,
            )

        elif donation.status != Donation.Status.SUCCESSFUL:
            return Response(
                {"error": "Donation is not pending."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    return Response(
        {"message": "Payment confirmed."},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def initiate_stripe_subscription(request, recurring_id):

    recurring = get_object_or_404(
        RecurringDonation,
        id=recurring_id,
        donor=request.user,
    )

    if recurring.payment_method != "stripe":
        return Response(
            {"error": "Invalid payment method."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if recurring.status != RecurringDonation.Status.PAUSED:
        return Response(
            {"error": "Subscription is not available for checkout."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if recurring.stripe_subscription_id:
        return Response(
            {"error": "Subscription already exists."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    success_url = (
        request.build_absolute_uri("/api/payments/stripe/subscription/verify/")
        + "?session_id={CHECKOUT_SESSION_ID}"
    )

    cancel_url = request.build_absolute_uri("/")

    session = create_stripe_subscription_session(
        recurring,
        success_url,
        cancel_url,
    )

    if session is None:
        return Response(
            {"error": "Stripe subscription checkout failed."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    recurring.stripe_session_id = session.id
    recurring.save(update_fields=["stripe_session_id"])

    return Response(
        {
            "payment_url": session.url,
            "session_id": session.id,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
def verify_stripe_subscription(request):

    session_id = request.query_params.get("session_id")

    if not session_id:
        return Response(
            {"error": "Session ID is missing."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    recurring = get_object_or_404(
        RecurringDonation,
        stripe_session_id=session_id,
        payment_method="stripe",
    )

    session = check_stripe_payment_status(session_id)

    if session is None:
        return Response(
            {"error": "Unable to verify payment."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if session.livemode or session.payment_status != "paid":
        return Response(
            {"error": "Payment not completed."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    expected_amount = int(recurring.stripe_amount_usd * 100)

    if (
        session.id != session_id
        or session.mode != "subscription"
        or session.currency != "usd"
        or session.amount_total != expected_amount
        or session.client_reference_id != str(recurring.pk)
        or not session.subscription
    ):
        return Response(
            {"error": "Payment details mismatch."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():

        recurring = RecurringDonation.objects.select_for_update().get(id=recurring.id)

        if recurring.status == RecurringDonation.Status.CANCELLED:
            return Response(
                {"error": "Subscription is cancelled."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if recurring.status == RecurringDonation.Status.PAUSED:
            recurring.stripe_subscription_id = session.subscription
            recurring.status = RecurringDonation.Status.ACTIVE

            recurring.save(
                update_fields=[
                    "stripe_subscription_id",
                    "status",
                    "updated_at",
                ]
            )

    return Response(
        {"message": "Subscription activated successfully."},
        status=status.HTTP_200_OK,
    )
