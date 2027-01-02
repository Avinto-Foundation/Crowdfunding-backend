from django.shortcuts import render

from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status


from .serializers import (
    DonationSerializer,
    DonationHistorySerializer,
    DonationReceiptSerializer,
    RecurringDonationSerializer,
)
from .models import Donation, RecurringDonation

from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.decorators import permission_classes

from decimal import Decimal, ROUND_HALF_UP
from core.models import PlatformSettings


@api_view(["POST"])
@permission_classes([AllowAny])
def preview_donation(request):
    serializer = DonationSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    settings = PlatformSettings.load()
    campaign = serializer.validated_data["campaign"]
    amount = serializer.validated_data["amount"]

    tip_percent = serializer.validated_data.get(
        "donor_tip_percent",
        settings.donor_tip_default_percent,
    )

    if campaign.is_disaster_relief:
        fee_percent = Decimal("0.00")
    elif campaign.organiser.role == "organisation":
        fee_percent = settings.organisation_fee_percent
    else:
        fee_percent = settings.standard_fee_percent

    fee_amount = (amount * fee_percent / 100).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    tip_amount = (amount * tip_percent / 100).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    total = amount + fee_amount + tip_amount

    return Response(
        {
            "platform_fee_percent": fee_percent,
            "platform_fee_amount": fee_amount,
            "donor_tip_amount": tip_amount,
            "total_payable_amount": total,
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def create_donation(request):
    serializer = DonationSerializer(data=request.data)

    if serializer.is_valid():
        with transaction.atomic():
            if request.user.is_authenticated:
                donation = serializer.save(donor=request.user)
            else:
                donation = serializer.save(donor=None)

            donation.campaign.lock()

        return Response(serializer.data, status=status.HTTP_201_CREATED)

    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_donations(request):
    donations = (
        Donation.objects.filter(donor=request.user)
        .select_related("campaign")
        .order_by("-created_at")
    )

    serializer = DonationHistorySerializer(
        donations,
        many=True,
    )

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def donation_receipt(request, pk):
    try:
        donation = Donation.objects.select_related("campaign").get(
            pk=pk,
            donor=request.user,
            status=Donation.Status.SUCCESSFUL,
        )
    except Donation.DoesNotExist:
        return Response(
            {"error": "Receipt not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    serializer = DonationReceiptSerializer(donation)

    return Response(
        serializer.data,
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_recurring_donation(request):
    serializer = RecurringDonationSerializer(data=request.data)

    if serializer.is_valid():
        donation = serializer.save(
            donor=request.user,
            status=RecurringDonation.Status.PAUSED,
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )
