from django.contrib import admin

from .models import KYCVerification


@admin.register(KYCVerification)
class KYCVerificationAdmin(admin.ModelAdmin):
    # Columns shown in the list view
    list_display = ("user", "status", "submitted_at", "reviewed_at", "reviewed_by")
    # Filters on the right side
    list_filter = ("status", "submitted_at")
    # Search box
    search_fields = ("user__email", "user__full_name", "pan_number", "id_number")
    # Default ordering: newest first
    ordering = ("-submitted_at",)

    # Group fields into sections
    fieldsets = [
        ("User", {
            "fields": ("user",),
        }),
        ("Status", {
            "fields": ("status", "rejection_reason", "reviewed_by", "reviewed_at"),
            "description": "Reviewed by and Reviewed at are filled automatically when you save.",
        }),
        ("Individual verification", {
            "fields": ("id_photo", "id_number", "phone_verified"),
            "description": "Required for users with role 'individual'.",
        }),
        ("Organisation verification", {
            "fields": ("organisation_name", "registration_certificate", "pan_number", "pan_document"),
            "description": "Required for users with role 'organisation'.",
        }),
    ]

    # Read-only fields (set by the system, not the admin)
    readonly_fields = ("submitted_at", "reviewed_at")

    # Auto-fill reviewed_by and reviewed_at on save
    def save_model(self, request, obj, form, change):
        if change and "status" in form.changed_data:
            # Only set these when the status actually changed
            obj.reviewed_by = request.user
            from django.utils import timezone
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)

    # Prevent approving an incomplete KYC
    def response_change(self, request, obj):
        if obj.status == KYCVerification.Status.APPROVED and not obj.is_complete():
            from django.contrib import messages
            messages.error(
                request,
                "Cannot approve — this KYC is missing required fields for the user's role."
            )
            # Force the status back to pending so the data stays consistent
            obj.status = KYCVerification.Status.PENDING
            obj.save()
        return super().response_change(request, obj)