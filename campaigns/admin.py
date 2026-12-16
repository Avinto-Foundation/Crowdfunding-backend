from django.contrib import admin
from .models import Campaign


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    """Admin list so staff can see, search and filter campaigns."""

    list_display = ("title", "organiser", "category", "funding_model",
                    "status", "is_locked", "deadline")
    list_filter = ("status", "category", "funding_model")
    search_fields = ("title", "organiser__email")
    readonly_fields = ("is_locked", "created_at", "updated_at")