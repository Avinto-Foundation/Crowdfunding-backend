from datetime import date

from django.db.models import Sum
from rest_framework import serializers

from .models import Campaign, RewardTier


class RewardTierSerializer(serializers.ModelSerializer):
    """Shows one reward tier, including how many pieces are still left."""

    left = serializers.IntegerField(read_only=True)

    class Meta:
        model = RewardTier
        fields = ("id", "name", "description", "amount", "quantity_total", "left")


class CampaignListSerializer(serializers.ModelSerializer):
    """Small serializer for the list view — no story, no tiers (fast page loads)."""

    organiser_email = serializers.CharField(source="organiser.email", read_only=True)

    raised = serializers.SerializerMethodField()
    donors = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = (
            "id",
            "title",
            "category",
            "funding_model",
            "goal_amount",
            "deadline",
            "cover_image",
            "organiser_email",
            "raised",
            "donors",
        )

    def get_raised(self, obj):
        total = obj.donations.filter(status="successful").aggregate(
            total=Sum("amount")
        )["total"]

        return float(total or 0)

    def get_donors(self, obj):
        return (
            obj.donations.filter(status="successful").values("email").distinct().count()
        )


class CampaignDetailSerializer(serializers.ModelSerializer):
    """Full serializer for one campaign — story + reward tiers included."""

    organiser_email = serializers.CharField(source="organiser.email", read_only=True)
    reward_tiers = RewardTierSerializer(many=True, read_only=True)

    raised = serializers.SerializerMethodField()
    donors = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = (
            "id",
            "title",
            "story",
            "category",
            "funding_model",
            "goal_amount",
            "deadline",
            "cover_image",
            "status",
            "rejection_reason",
            "is_locked",
            "organiser_email",
            "reward_tiers",
            "created_at",
            "raised",
            "donors",
        )

    def get_raised(self, obj):
        total = obj.donations.filter(status="successful").aggregate(
            total=Sum("amount")
        )["total"]

        return float(total or 0)

    def get_donors(self, obj):
        return (
            obj.donations.filter(status="successful").values("email").distinct().count()
        )


class CampaignWriteSerializer(serializers.ModelSerializer):
    """Checks the data when an organiser creates or edits a campaign."""

    class Meta:
        model = Campaign
        fields = (
            "title",
            "story",
            "category",
            "funding_model",
            "goal_amount",
            "deadline",
            "cover_image",
        )

    def validate_goal_amount(self, value):
        """The goal must be a positive NPR amount."""
        if value <= 0:
            raise serializers.ValidationError("Goal amount must be greater than 0.")
        return value

    def validate_deadline(self, value):
        """The deadline cannot be in the past."""
        if value and value < date.today():
            raise serializers.ValidationError("Deadline cannot be in the past.")
        return value
