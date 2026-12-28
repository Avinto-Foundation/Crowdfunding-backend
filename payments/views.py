import base64
import binascii
import json

from uuid import UUID

from django.conf import settings
from django.shortcuts import get_object_or_404

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from donations.models import Donation
from .services import (
    generate_esewa_signature,
    decode_esewa_response,
    verify_esewa_signature,
    validate_esewa_donation,
    check_esewa_payment_status,
)
from decimal import Decimal, InvalidOperation


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def initiate_esewa_payment(request, donation_id):

    donation = get_object_or_404(Donation, id=donation_id, donor=request.user)

    if donation.status != Donation.Status.PENDING:
        return Response(
            {"error": "Donation is not pending."}, status=status.HTTP_400_BAD_REQUEST
        )

    if donation.payment_method != "esewa":
        return Response(
            {"error": "Invalid payment method."}, status=status.HTTP_400_BAD_REQUEST
        )

    total_amount = str(donation.total_payable_amount)
    transaction_uuid = str(donation.transaction_reference)

    signature = generate_esewa_signature(total_amount, transaction_uuid)

    return Response(
        {
            "payment_url": settings.ESEWA_PAYMENT_URL,
            "amount": total_amount,
            "tax_amount": "0",
            "product_service_charge": "0",
            "product_delivery_charge": "0",
            "total_amount": total_amount,
            "transaction_uuid": transaction_uuid,
            "product_code": settings.ESEWA_MERCHANT_ID,
            "signed_field_names": "total_amount,transaction_uuid,product_code",
            "signature": signature,
        }
    )


def decode_esewa_response(encoded_data):
    try:
        decoded_data = base64.b64decode(encoded_data, validate=True)
        return json.loads(decoded_data.decode("utf-8"))

    except (binascii.Error, ValueError, UnicodeDecodeError, TypeError):
        return None


@api_view(["GET"])
def esewa_success(request):
    encoded_data = request.query_params.get("data")

    data = decode_esewa_response(encoded_data)

    if not isinstance(data, dict):
        return Response(
            {"error": "Invalid callback data."}, status=status.HTTP_400_BAD_REQUEST
        )

    if not verify_esewa_signature(data):
        return Response(
            {"error": "Invalid signature."}, status=status.HTTP_400_BAD_REQUEST
        )

    try:
        transaction_uuid = UUID(data["transaction_uuid"])
    except (ValueError, TypeError, KeyError, AttributeError):
        return Response(
            {"error": "Invalid transaction UUID."}, status=status.HTTP_400_BAD_REQUEST
        )

    donation = Donation.objects.filter(transaction_reference=transaction_uuid).first()

    if donation is None:
        return Response(
            {"error": "Donation not found."}, status=status.HTTP_404_NOT_FOUND
        )

    if not validate_esewa_donation(data, donation):
        return Response(
            {"error": "Invalid donation details."}, status=status.HTTP_400_BAD_REQUEST
        )

    payment_status = check_esewa_payment_status(donation)

    if not isinstance(payment_status, dict):
        return Response(
            {"error": "Unable to confirm payment."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if payment_status.get("status") != "COMPLETE":
        return Response(
            {"error": "Payment not confirmed."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        confirmed_amount = Decimal(str(payment_status["total_amount"]))
    except (KeyError, InvalidOperation, ValueError):
        return Response(
            {"error": "Invalid payment status response."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if (
        payment_status.get("product_code") != settings.ESEWA_MERCHANT_ID
        or payment_status.get("transaction_uuid") != str(donation.transaction_reference)
        or not confirmed_amount.is_finite()
        or confirmed_amount != donation.total_payable_amount
    ):
        return Response(
            {"error": "Payment confirmation mismatch."},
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
