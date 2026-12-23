# Create your models here.
from django.conf import settings
from django.db import models
from django.db.models import F


class Campaign(models.Model):
    """One fundraising campaign made by an organiser."""

    CATEGORY_CHOICES = [
        ("education", "Education"),
        ("health", "Health"),
        ("disaster_relief", "Disaster relief"),
        ("environment", "Environment"),
        ("animals", "Animals"),
        ("community", "Community"),
        ("other", "Other"),
    ]

    FUNDING_MODEL_CHOICES = [
        ("all_or_nothing", "All or nothing"),
        ("keep_what_you_raise", "Keep what you raise"),
        ("flexible", "Flexible"),
    ]

    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("pending", "Pending review"),
        ("reviewed", "First approval completed"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    organiser = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="campaigns"
    )
    title = models.CharField(max_length=120)
    story = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    funding_model = models.CharField(max_length=30, choices=FUNDING_MODEL_CHOICES)
    goal_amount = models.DecimalField(max_digits=12, decimal_places=2)
    deadline = models.DateField(null=True, blank=True)
    cover_image = models.ImageField(upload_to="campaigns/", null=True, blank=True)
    is_disaster_relief = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="draft")
    rejection_reason = models.CharField(max_length=255, blank=True)
    is_locked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        """Show the campaign title in admin and shell."""
        return self.title

    def lock(self):
        """Freeze editing once the first donation arrives."""
        self.is_locked = True
        self.save(update_fields=["is_locked"])


class RewardTier(models.Model):
    """A thank-you gift donors get when they donate a set amount."""

    campaign = models.ForeignKey(
        Campaign,
        on_delete=models.CASCADE,
        related_name="reward_tiers",
    )
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    quantity_total = models.PositiveIntegerField()
    quantity_claimed = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["amount"]

    def __str__(self):
        """Show the tier name with its campaign in admin lists."""
        return f"{self.name} — {self.campaign.title}"

    @property
    def left(self):
        """How many rewards are still available."""
        return self.quantity_total - self.quantity_claimed

    def claim_one(self):
        """Take one reward safely so two donors can never get the last one."""
        updated = RewardTier.objects.filter(
            pk=self.pk, quantity_claimed__lt=F("quantity_total")
        ).update(quantity_claimed=F("quantity_claimed") + 1)
        return updated == 1

    def release_one(self):
        """Give one reward back when a donation is refunded."""
        updated = RewardTier.objects.filter(pk=self.pk, quantity_claimed__gt=0).update(
            quantity_claimed=F("quantity_claimed") - 1
        )
        return updated == 1
