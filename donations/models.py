import uuid
from decimal import Decimal
from django.conf import settings

from django.db import models


class Donation(models.Model):

    platform_fee_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    platform_fee_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    donor_tip_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    donor_tip_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    provider_fee_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    total_payable_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESSFUL = "successful", "Successful"
        FAILED = "failed", "Failed"
        REFUND_REQUIRED = "refund_required", "Refund required"

    donor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="donations",
    )

    campaign = models.ForeignKey(
        "campaigns.Campaign", on_delete=models.CASCADE, related_name="donations"
    )

    reward_tier = models.ForeignKey(
        "campaigns.RewardTier",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="donations",
    )

    donor_name = models.CharField(max_length=120)

    email = models.EmailField()

    amount = models.DecimalField(max_digits=12, decimal_places=2)

    payment_method = models.CharField(max_length=50, default="khalti")

    khalti_pidx = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    stripe_session_id = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    stripe_amount_usd = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    transaction_reference = models.UUIDField(
        default=uuid.uuid4, editable=False, unique=True
    )

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.donor_name} - {self.campaign.title}"


class RecurringDonation(models.Model):

    class Frequency(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        YEARLY = "yearly", "Yearly"

    donor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recurring_donations",
    )

    campaign = models.ForeignKey(
        "campaigns.Campaign",
        on_delete=models.CASCADE,
        related_name="recurring_donations",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    frequency = models.CharField(
        max_length=10,
        choices=Frequency.choices,
        default=Frequency.MONTHLY,
    )

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        CANCELLED = "cancelled", "Cancelled"

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )

    stripe_session_id = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    stripe_amount_usd = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0.00,
    )

    stripe_subscription_id = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    payment_method = models.CharField(
        max_length=20,
        choices=[
            ("stripe", "Stripe"),
            ("khalti", "Khalti"),
        ],
        default="stripe",
    )

    next_payment_date = models.DateField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
