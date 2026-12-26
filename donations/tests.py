from django.test import TestCase
from django.contrib.auth import get_user_model
from decimal import Decimal

from campaigns.models import Campaign
from donations.models import Donation

from datetime import timedelta
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework import status

User = get_user_model()


class DonationModelTest(TestCase):

    def setUp(self):
        self.organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
            full_name="Test Organiser",
            role="individual",
        )

        self.donor = User.objects.create_user(
            email="donor@example.com",
            password="testpass123",
            full_name="Test Donor",
            role="donor",
        )

        self.campaign = Campaign.objects.create(
            organiser=self.organiser,
            title="Education Support",
            story="Supporting students",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("50000.00"),
            status="approved",
        )

        self.donation = Donation.objects.create(
            donor=self.donor,
            campaign=self.campaign,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
        )

    def test_default_status(self):
        self.assertEqual(self.donation.status, Donation.Status.PENDING)

    def test_default_payment_method(self):
        self.assertEqual(self.donation.payment_method, "esewa")

    def test_transaction_reference_exists(self):
        self.assertIsNotNone(self.donation.transaction_reference)

    def test_unique_transaction_reference(self):
        second_donation = Donation.objects.create(
            donor=self.donor,
            campaign=self.campaign,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("500.00"),
        )

        self.assertNotEqual(
            self.donation.transaction_reference, second_donation.transaction_reference
        )

    def test_campaign_link(self):
        self.assertEqual(self.donation.campaign, self.campaign)

    def test_donor_link(self):
        self.assertEqual(self.donation.donor, self.donor)

    def test_donation_string(self):
        self.assertEqual(str(self.donation), "Test Donor - Education Support")


class DonationAPITest(APITestCase):

    def setUp(self):
        self.organiser = User.objects.create_user(
            email="organiser2@example.com",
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

        self.data = {
            "campaign": self.campaign.id,
            "donor_name": "Test Donor",
            "email": "donor@example.com",
            "amount": "1000.00",
        }

        self.url = "/api/donations/create/"

    def test_valid_donation(self):
        response = self.client.post(self.url, self.data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_unapproved_campaign(self):
        self.campaign.status = "pending"
        self.campaign.save()

        response = self.client.post(self.url, self.data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_expired_campaign(self):
        self.campaign.deadline = timezone.localdate() - timedelta(days=1)
        self.campaign.save()

        response = self.client.post(self.url, self.data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_zero_amount(self):
        self.data["amount"] = "0.00"

        response = self.client.post(self.url, self.data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_negative_amount(self):
        self.data["amount"] = "-100.00"

        response = self.client.post(self.url, self.data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_campaign_without_deadline(self):
        self.campaign.deadline = None
        self.campaign.save()

        response = self.client.post(self.url, self.data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
