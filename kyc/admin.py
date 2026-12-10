from django import forms
from django.contrib import admin, messages
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.utils import timezone

from .emails import send_kyc_rejection_email
from .models import KYCVerification


class RejectionForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4}),
        required=True,
        help_text="This reason will be emailed to each selected user.",
    )


@admin.register(KYCVerification)
class KYCVerificationAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "submitted_at", "reviewed_at", "reviewed_by")
    list_filter = ("status", "submitted_at")
    search_fields = ("user__email", "user__full_name", "pan_number", "id_number")
    ordering = ("-submitted_at",)

    fieldsets = [
        ("User", {"fields": ("user",)}),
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
    readonly_fields = ("submitted_at", "reviewed_at")

    actions = ["approve_selected", "reject_selected"]

    def save_model(self, request, obj, form, change):
        if change and "status" in form.changed_data:
            obj.reviewed_by = request.user
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)

    def response_change(self, request, obj):
        if obj.status == KYCVerification.Status.APPROVED and not obj.is_complete():
            messages.error(
                request,
                "Cannot approve - this KYC is missing required fields for the user's role.",
            )
            obj.status = KYCVerification.Status.PENDING
            obj.save()
        return super().response_change(request, obj)

    @admin.action(description="Approve selected")
    def approve_selected(self, request, queryset):
        approved = 0
        skipped = 0
        for kyc in queryset:
            if not kyc.is_complete():
                skipped += 1
                continue
            kyc.status = KYCVerification.Status.APPROVED
            kyc.rejection_reason = ""
            kyc.reviewed_by = request.user
            kyc.reviewed_at = timezone.now()
            kyc.save()
            approved += 1

        if approved:
            self.message_user(request, f"{approved} KYC(s) approved.", messages.SUCCESS)
        if skipped:
            self.message_user(
                request,
                f"{skipped} KYC(s) skipped - missing required fields.",
                messages.WARNING,
            )

    @admin.action(description="Reject selected")
    def reject_selected(self, request, queryset):
        print(f"DEBUG A: reject_selected called, POST={request.POST.dict()}")
        print(f"DEBUG B: queryset count = {queryset.count()}")

        if "apply" in request.POST:
            form = RejectionForm(request.POST)
            print(f"DEBUG C: form.is_valid() = {form.is_valid()}")
            if form.is_valid():
                reason = form.cleaned_data["reason"]
                print(f"DEBUG D: reason = {reason}")
                count = 0
                for kyc in queryset:
                    print(f"DEBUG E: processing {kyc.user.email}")
                    kyc.status = KYCVerification.Status.REJECTED
                    kyc.rejection_reason = reason
                    kyc.reviewed_by = request.user
                    kyc.reviewed_at = timezone.now()
                    kyc.save()
                    send_kyc_rejection_email(kyc)
                    count += 1
                self.message_user(
                    request,
                    f"{count} KYC(s) rejected. Email sent to each user.",
                    messages.SUCCESS,
                )
                return HttpResponseRedirect(request.get_full_path())
        else:
            form = RejectionForm()

        return render(request, "admin/kyc/reject_intermediate.html", {
            "form": form,
            "queryset": queryset,
            "opts": self.model._meta,
        })
