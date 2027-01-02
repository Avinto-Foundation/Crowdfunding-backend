from decimal import Decimal, ROUND_HALF_UP
from django.utils import timezone
from rest_framework import serializers
from .models import Donation, RecurringDonation
from core.models import PlatformSettings
from campaigns.models import RewardTier


class DonationSerializer(serializers.ModelSerializer):

    payment_method = serializers.ChoiceField(
        choices=["esewa", "khalti"],
        default="khalti",
    )

    reward_tier = serializers.PrimaryKeyRelatedField(
        queryset=RewardTier.objects.all(),
        required=False,
        allow_null=True,
    )

    donor_tip_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0.00"),
        max_value=Decimal("100.00"),
        required=False,
    )

    class Meta:
        model = Donation
        fields = [
            "id",
            "campaign",
            "reward_tier",
            "donor_name",
            "email",
            "amount",
            "payment_method",
            "donor_tip_percent",
            "donor_tip_amount",
            "platform_fee_percent",
            "platform_fee_amount",
            "provider_fee_amount",
            "total_payable_amount",
            "transaction_reference",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "donor_tip_amount",
            "platform_fee_percent",
            "platform_fee_amount",
            "provider_fee_amount",
            "total_payable_amount",
            "transaction_reference",
            "created_at",
        ]

    def validate_amount(self, value):

        settings = PlatformSettings.load()

        if value < settings.minimum_donation_npr:
            raise serializers.ValidationError(
                f"Minimum donation is NPR {settings.minimum_donation_npr}."
            )
        return value

    def validate_campaign(self, value):
        if value.status != "approved":
            raise serializers.ValidationError(
                "You can only donate to approved campaigns."
            )
        if value.deadline and value.deadline < timezone.localdate():
            raise serializers.ValidationError("This campaign has already expired.")

        return value

    def validate(self, attrs):
        campaign = attrs.get("campaign")
        reward_tier = attrs.get("reward_tier")

        if reward_tier:
            if reward_tier.campaign_id != campaign.id:
                raise serializers.ValidationError(
                    {"reward_tier": "This reward does not belong to this campaign."}
                )

            if reward_tier.left <= 0:
                raise serializers.ValidationError(
                    {"reward_tier": "This reward is out of stock."}
                )

        return attrs

    def create(self, validated_data):
        settings = PlatformSettings.load()
        campaign = validated_data["campaign"]
        amount = validated_data["amount"]

        tip_percent = validated_data.get(
            "donor_tip_percent",
            settings.donor_tip_default_percent,
        )

        if campaign.is_disaster_relief:
            fee_percent = Decimal("0.00")

        elif campaign.organiser.role == "organisation":
            fee_percent = settings.organisation_fee_percent

        else:
            fee_percent = settings.standard_fee_percent

        fee_amount = (amount * fee_percent / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        tip_amount = (amount * tip_percent / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        validated_data["platform_fee_percent"] = fee_percent
        validated_data["platform_fee_amount"] = fee_amount
        validated_data["donor_tip_percent"] = tip_percent
        validated_data["donor_tip_amount"] = tip_amount
        validated_data["total_payable_amount"] = (
            amount + fee_amount + tip_amount
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        return super().create(validated_data)


# return donation data history
class MyDonationSerializer(serializers.ModelSerializer):
    campaign_title = serializers.CharField(
        source="campaign.title",
        read_only=True,
    )

    class Meta:
        model = Donation
        fields = (
            "id",
            "campaign",
            "campaign_title",
            "amount",
            "status",
            "created_at",
        )
        read_only_fields = fields


# return receipt detailed data
class DonationReceiptSerializer(serializers.ModelSerializer):
    campaign_title = serializers.CharField(
        source="campaign.title",
        read_only=True,
    )

    class Meta:
        model = Donation
        fields = (
            "id",
            "transaction_reference",
            "campaign",
            "campaign_title",
            "donor_name",
            "email",
            "amount",
            "donor_tip_percent",
            "donor_tip_amount",
            "platform_fee_percent",
            "platform_fee_amount",
            "provider_fee_amount",
            "total_payable_amount",
            "payment_method",
            "status",
            "created_at",
        )
        read_only_fields = fields


class DonationHistorySerializer(serializers.ModelSerializer):
    campaign_title = serializers.CharField(
        source="campaign.title",
        read_only=True,
    )

    class Meta:
        model = Donation
        fields = (
            "id",
            "campaign",
            "campaign_title",
            "amount",
            "status",
            "created_at",
        )
        read_only_fields = fields


class RecurringDonationSerializer(serializers.ModelSerializer):

    class Meta:
        model = RecurringDonation
        fields = [
            "id",
            "campaign",
            "amount",
            "frequency",
            "payment_method",
            "status",
            "stripe_subscription_id",
            "next_payment_date",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "status",
            "stripe_subscription_id",
            "next_payment_date",
            "created_at",
        ]

    def validate_campaign(self, value):
        if value.status != "approved":
            raise serializers.ValidationError(
                "You can only donate to approved campaigns."
            )

        if value.deadline and value.deadline < timezone.localdate():
            raise serializers.ValidationError("This campaign has already expired.")

        return value

    def validate_amount(self, value):
        settings = PlatformSettings.load()

        if value < settings.minimum_donation_npr:
            raise serializers.ValidationError(
                f"Minimum donation is NPR {settings.minimum_donation_npr}."
            )

        return value
