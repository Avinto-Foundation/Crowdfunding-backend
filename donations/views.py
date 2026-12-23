from django.shortcuts import render

from django.db import transaction
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from .serializers import DonationSerializer


@api_view(["POST"])
def create_donation(request):
    serializer = DonationSerializer(data=request.data)

    if serializer.is_valid():
        with transaction.atomic():
            donation = serializer.save()
            donation.campaign.lock()


        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST
    )