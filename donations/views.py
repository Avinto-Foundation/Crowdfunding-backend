from django.shortcuts import render

from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from .serializers import (
    DonationSerializer,
    DonationHistorySerializer,
    DonationReceiptSerializer,
)
from .models import Donation

from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import permission_classes


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_donation(request):
    serializer = DonationSerializer(data=request.data)

    if serializer.is_valid():
        with transaction.atomic():
            donation = serializer.save(donor=request.user)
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
