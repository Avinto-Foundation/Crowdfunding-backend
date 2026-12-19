from django.contrib import admin
from .models import Campaign , RewardTier

class RewardTierInline(admin.TabularInline):
    """Edit a campaign's reward tiers right on the campaign page."""

    model = RewardTier
    extra = 1


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    """Admin list so staff can see, search and filter campaigns."""

    list_display = ("title", "organiser", "category", "funding_model",
                    "status", "is_locked", "deadline")
    list_filter = ("status", "category", "funding_model")
    search_fields = ("title", "organiser__email")
    readonly_fields = ("is_locked", "created_at", "updated_at")   
    inlines = [RewardTierInline]
