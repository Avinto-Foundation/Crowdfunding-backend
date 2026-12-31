from django.test import SimpleTestCase, override_settings
from django.conf import settings
from .services import (
    send_khalti_payment,
    check_khalti_payment_status,
)
from django.contrib.auth import get_user_model
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone

from rest_framework.test import APITestCase
from rest_framework import status

from campaigns.models import Campaign
from donations.models import Donation

from unittest.mock import patch
from urllib.error import URLError

User = get_user_model()


class KhaltiPaymentTest(APITestCase):

    def setUp(self):
        self.donor = User.objects.create_user(
            email="donor@example.com",
            password="testpass123",
            full_name="Test Donor",
            role="donor",
        )

        self.organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
            full_name="Test Organiser",
            role="individual",
        )

        self.campaign = Campaign.objects.create(
            organiser=self.organiser,
            title="Education Support",
            story="Supporting students",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("50000.00"),
            status="approved",
            deadline=timezone.localdate() + timedelta(days=10),
        )

        self.donation = Donation.objects.create(
            donor=self.donor,
            campaign=self.campaign,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1030.00"),
            payment_method="khalti",
        )

    @patch("payments.views.send_khalti_payment")
    def test_initiate_khalti_payment(self, mock_payment):
        mock_payment.return_value = {
            "pidx": "test-pidx",
            "payment_url": "https://example.com/payment",
        }

        self.client.force_authenticate(user=self.donor)
        response = self.client.post(
            f"/api/payments/khalti/initiate/{self.donation.id}/"
        )

        self.assertEqual(response.status_code, 200)
        self.donation.refresh_from_db()
        self.assertEqual(self.donation.khalti_pidx, "test-pidx")

    @patch("payments.views.check_khalti_payment_status")
    def test_verify_khalti_payment(self, mock_status):
        self.donation.khalti_pidx = "test-pidx"
        self.donation.save()

        mock_status.return_value = {
            "pidx": "test-pidx",
            "status": "Completed",
            "total_amount": 103000,
        }

        response = self.client.get(
            "/api/payments/khalti/verify/", {"pidx": "test-pidx"}
        )

        self.assertEqual(response.status_code, 200)
        self.donation.refresh_from_db()
        self.assertEqual(self.donation.status, Donation.Status.SUCCESSFUL)
