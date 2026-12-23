from django.db import models


class Donation(models.Model):

    campaign = models.ForeignKey(
        "campaigns.Campaign",
        on_delete=models.CASCADE,
        related_name="donations"
    )

    donor_name = models.CharField(max_length=120)

    email = models.EmailField()

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.donor_name} - {self.campaign.title}"