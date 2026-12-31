from django.conf import settings
from django.shortcuts import get_object_or_404

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from donations.models import Donation
from .services import (
    send_khalti_payment,
    check_khalti_payment_status,
)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def initiate_khalti_payment(request, donation_id):

    donation = get_object_or_404(Donation, id=donation_id, donor=request.user)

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

    updated = Donation.objects.filter(
        id=donation.id,
        status=Donation.Status.PENDING,
    ).update(status=Donation.Status.SUCCESSFUL)

    if not updated:
        donation.refresh_from_db()

        if donation.status != Donation.Status.SUCCESSFUL:
            return Response(
                {"error": "Donation is not pending."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    return Response(
        {"message": "Payment confirmed."},
        status=status.HTTP_200_OK,
    )
