from django.contrib import admin, messages
from django import forms
from django.shortcuts import render

from .models import Campaign, RewardTier


class RejectForm(forms.Form):
    """Admin must type why the campaign is rejected."""

    reason = forms.CharField(
        max_length=255,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="The organiser will see this reason.",
    )


class RewardTierInline(admin.TabularInline):
    """Edit reward tiers on the campaign page."""

    model = RewardTier
    extra = 1


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    """Admin list and moderation actions for campaigns."""

    list_display = (
        "title",
        "organiser",
        "category",
        "funding_model",
        "status",
        "is_disaster_relief",
        "is_locked",
        "deadline",
    )

    list_filter = (
        "status",
        "is_disaster_relief",
        "category",
        "funding_model",
    )

    search_fields = ("title", "organiser__email")
    readonly_fields = ("is_locked", "created_at", "updated_at")
    inlines = [RewardTierInline]

    actions = [
        "approve_selected",
        "approve_disaster_relief",
        "final_approve_disaster_relief",
        "reject_selected",
    ]

    @admin.action(description="Approve selected campaigns")
    def approve_selected(self, request, queryset):
        # Approve pending campaigns except disaster-relief campaigns.
        pending = queryset.filter(status="pending")
        normal = pending.filter(is_disaster_relief=False)
        waiting = pending.filter(is_disaster_relief=True).count()

        done = normal.update(
            status="approved",
            rejection_reason="",
        )

        self.message_user(
            request,
            f"{done} campaign(s) approved.",
            messages.SUCCESS,
        )

        if waiting:
            self.message_user(
                request,
                f"{waiting} disaster-relief campaign(s) skipped. "
                "Use 'Approve disaster relief' for them.",
                messages.WARNING,
            )

    @admin.action(description="Approve disaster relief (extra approval)")
    def approve_disaster_relief(self, request, queryset):
        pending = queryset.filter(
            status="pending",
            is_disaster_relief=True,
        )

        done = pending.update(
            status="reviewed",
            rejection_reason="",
        )

        self.message_user(
            request,
            f"{done} disaster-relief campaign(s) approved.",
            messages.SUCCESS,
        )

    @admin.action(description="Final approval for disaster relief")
    def final_approve_disaster_relief(self, request, queryset):
        reviewed = queryset.filter(
            status="reviewed",
            is_disaster_relief=True,
        )

        done = reviewed.update(
            status="approved",
            rejection_reason="",
        )

        self.message_user(
            request,
            f"{done} disaster-relief campaign(s) finally approved.",
            messages.SUCCESS,
        )

    @admin.action(description="Reject selected campaigns with a reason")
    def reject_selected(self, request, queryset):
        if "apply" in request.POST:
            form = RejectForm(request.POST)

            if form.is_valid():
                done = queryset.filter(status="pending").update(
                    status="rejected",
                    rejection_reason=form.cleaned_data["reason"],
                )

                self.message_user(
                    request,
                    f"{done} campaign(s) rejected.",
                    messages.SUCCESS,
                )
                return None
        else:
            form = RejectForm()

        return render(
            request,
            "admin/campaigns/reject_with_reason.html",
            {
                "form": form,
                "queryset": queryset,
                "opts": self.model._meta,
            },
        )
