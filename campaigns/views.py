from django.db.migrations import serializer
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from urllib3 import request

from .models import Campaign
from .serializers import (
    CampaignDetailSerializer,
    CampaignListSerializer,
    CampaignWriteSerializer,
)


def kyc_is_approved(user):
    """True when this user has an approved KYC.

    ADJUST THIS ONE FUNCTION to your own KYC model (kyc/models.py herera):
    - Your KYC is OneToOne with related_name="kyc"  -> keep it as it is.
    - Your KYC model is separate / related_name is different, e.g.:
          from kyc.models import KycSubmission
          return KycSubmission.objects.filter(user=user, status="approved").exists()
    """
    return hasattr(user, "kyc") and user.kyc.status == "approved"


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticatedOrReadOnly])
def campaign_list_create(request):
    """GET: public list of approved campaigns (?q= search, ?category= filter).
    POST: an organiser with approved KYC creates a campaign (starts as draft)."""
    if request.method == "GET":
        campaigns = Campaign.objects.filter(status="approved").order_by("-created_at")

        q = request.query_params.get("q")
        if q:
            campaigns = campaigns.filter(Q(title__icontains=q) | Q(story__icontains=q))

        category = request.query_params.get("category")
        if category:
            campaigns = campaigns.filter(category=category)

        funding_model = request.query_params.get("funding_model")
        if funding_model:
            campaigns = campaigns.filter(funding_model=funding_model)

        return Response(CampaignListSerializer(campaigns, many=True).data)

    # POST — only users whose KYC was approved can create a campaign
    if not kyc_is_approved(request.user):
        return Response(
            {"detail": "Your KYC must be approved before you can create a campaign."},
            status=403,
        )

    serializer = CampaignWriteSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    campaign = serializer.save(
        organiser=request.user,
        is_disaster_relief=(serializer.validated_data["category"] == "disaster_relief"),
    )
    return Response(CampaignDetailSerializer(campaign).data, status=201)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticatedOrReadOnly])
def campaign_detail(request, pk):
    """GET: anyone sees an approved campaign; the organiser also sees their drafts.
    PATCH: the organiser edits their own campaign while it is still editable."""
    campaign = get_object_or_404(Campaign, pk=pk)
    is_owner = request.user.is_authenticated and campaign.organiser == request.user

    if request.method == "GET":
        if campaign.status != "approved" and not is_owner:
            return Response({"detail": "Campaign not found."}, status=404)
        return Response(CampaignDetailSerializer(campaign).data)

    # PATCH — three edit rules, checked in order
    if not is_owner:
        return Response({"detail": "This is not your campaign."}, status=403)
    if campaign.is_locked:
        return Response(
            {"detail": "This campaign is locked — the first donation has arrived."},
            status=403,
        )
    if campaign.status not in ("draft", "rejected"):
        return Response(
            {"detail": "Only drafts or rejected campaigns can be edited."},
            status=403,
        )

    serializer = CampaignWriteSerializer(campaign, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    campaign = serializer.save(
        organiser=request.user,
        is_disaster_relief=(
            serializer.validated_data.get("category", campaign.category)
            == "disaster_relief"
        ),
    )

    return Response(CampaignDetailSerializer(campaign).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def campaign_submit(request, pk):
    """The organiser sends their draft (or rejected campaign) to admin for review."""
    campaign = get_object_or_404(Campaign, pk=pk, organiser=request.user)

    if campaign.status not in ("draft", "rejected"):
        return Response(
            {"detail": "This campaign is already under review or live."},
            status=400,
        )

    campaign.status = "pending"
    campaign.save(update_fields=["status"])
    return Response(CampaignDetailSerializer(campaign).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_campaigns(request):
    campaigns = Campaign.objects.filter(organiser=request.user).order_by("-created_at")

    return Response(CampaignDetailSerializer(campaigns, many=True).data)
