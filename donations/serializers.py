from django.utils import timezone
from rest_framework import serializers
from .models import Donation


class DonationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Donation
        fields = [
            "id",
            "campaign",
            "donor_name",
            "email",
            "amount",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "Donation amount must be greater than zero."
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
