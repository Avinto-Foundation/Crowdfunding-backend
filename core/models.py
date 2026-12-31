from django.db import models


class PlatformSettings(models.Model):
    """Singleton: only one row should ever exist. Edited in Django Admin."""

    # Fees (percentages stored as decimals, e.g. 3.00 = 3%)
    standard_fee_percent = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=3.00,
        help_text="Standard platform fee for individuals (e.g. 3.00 = 3%)",
    )
    organisation_fee_percent = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=2.00,
        help_text="Reduced fee for verified organisations (e.g. 2.00 = 2%)",
    )
    donor_tip_default_percent = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=0.00,
        help_text="Default optional tip shown to donors (0.00 = no tip)",
    )

    # Donation rules
    minimum_donation_npr = models.PositiveIntegerField(
        default=100, help_text="Smallest donation amount accepted in NPR"
    )

    # Payout rules
    first_payout_hold_days = models.PositiveIntegerField(
        default=7,
        help_text="Days after the first donation before a payout can be requested",
    )
    payout_review_threshold_npr = models.PositiveIntegerField(
        default=500000,
        help_text="Payouts at or above this amount need manual admin review",
    )

    usd_to_npr_rate = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=140.00,
        help_text="NPR value of 1 USD (test exchange rate)",
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Platform setting"
        verbose_name_plural = "Platform settings"

    def __str__(self):
        return "Platform settings"

    @classmethod
    def load(cls):
        """Always return the single settings row. Create it on first call."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
