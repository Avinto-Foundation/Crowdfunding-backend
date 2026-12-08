from django.conf import settings
from django.db import models


class KYCVerification(models.Model):
    """One KYC record per user. Status drives what the user can do."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    # --- Link to the user (one user = one KYC record) ---
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="kyc",
    )

    # --- Status and review info ---
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    rejection_reason = models.TextField(blank=True, default="")
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="kyc_reviews",
        limit_choices_to={"is_staff": True},
    )

    # --- Individual fields (ID photo + phone check) ---
    id_photo = models.ImageField(upload_to="kyc/id/", null=True, blank=True)
    id_number = models.CharField(max_length=50, blank=True, default="")
    phone_verified = models.BooleanField(default=False)

    # --- Organisation fields (certificate + PAN) ---
    organisation_name = models.CharField(max_length=200, blank=True, default="")
    registration_certificate = models.ImageField(upload_to="kyc/cert/", null=True, blank=True)
    pan_number = models.CharField(max_length=20, blank=True, default="")
    pan_document = models.ImageField(upload_to="kyc/pan/", null=True, blank=True)

    class Meta:
        verbose_name = "KYC verification"
        verbose_name_plural = "KYC verifications"
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.user.email} — {self.status}"

    @property
    def is_individual(self):
        return self.user.role == "individual"

    @property
    def is_organisation(self):
        return self.user.role == "organisation"

    def is_complete(self):
        """True if the user has uploaded everything their role requires."""
        if self.is_organisation:
            return bool(
                self.organisation_name
                and self.registration_certificate
                and self.pan_number
                and self.pan_document
            )
        # Donors do not need KYC, but if they submit, treat as individual
        return bool(self.id_photo and self.id_number and self.phone_verified)