from rest_framework import serializers

from .models import KYCVerification


class KYCSerializer(serializers.ModelSerializer):
    """Serializer for viewing and submitting KYC records."""

    class Meta:
        model = KYCVerification
        fields = [
            "id",
            "status",
            "rejection_reason",
            "submitted_at",
            "reviewed_at",
            # Individual fields
            "id_photo",
            "id_number",
            "phone_verified",
            # Organisation fields
            "organisation_name",
            "registration_certificate",
            "pan_number",
            "pan_document",
        ]
        read_only_fields = [
            "id",
            "status",
            "rejection_reason",
            "submitted_at",
            "reviewed_at",
            "phone_verified",
        ]

    def validate(self, data):
        """Check the right fields are present based on the user's role."""
        user = self.context["request"].user
        is_organisation = user.role == "organisation"

        if is_organisation:
            required = ["organisation_name", "registration_certificate", "pan_number", "pan_document"]
            missing = [f for f in required if not data.get(f)]
            if missing:
                raise serializers.ValidationError(
                    {f: "This field is required for organisations." for f in missing}
                )
        else:
            # Individuals (and donors, if they submit)
            required = ["id_photo", "id_number"]
            missing = [f for f in required if not data.get(f)]
            if missing:
                raise serializers.ValidationError(
                    {f: "This field is required." for f in missing}
                )

        return data