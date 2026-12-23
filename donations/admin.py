from django.contrib import admin
from .models import Donation


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = (
        "donor_name",
        "email",
        "campaign",
        "amount",
        "created_at",
    )

    search_fields = (
        "donor_name",
        "email",
        "campaign__title",
    )

    list_filter = ("created_at",)