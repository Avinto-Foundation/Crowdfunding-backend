from django.contrib import admin

from .models import PlatformSettings


@admin.register(PlatformSettings)
class PlatformSettingsAdmin(admin.ModelAdmin):
    # Group the 6 fields into sections, so the form is easy to read
    fieldsets = [
        ("Fees (percent)", {
            "fields": ("standard_fee_percent", "organisation_fee_percent", "donor_tip_default_percent"),
            "description": "Stored as a percentage. 3.00 means 3%.",
        }),
        ("Donations", {
            "fields": ("minimum_donation_npr",),
        }),
        ("Payouts", {
            "fields": ("first_payout_hold_days", "payout_review_threshold_npr"),
        }),
    ]

    # Show these as read-only in the form
    readonly_fields = ("updated_at",)

    # Prevent adding a second row — there should only ever be one
    def has_add_permission(self, request):
        return not PlatformSettings.objects.exists()

    # Prevent deleting the row
    def has_delete_permission(self, request, obj=None):
        return False