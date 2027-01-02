from django.test import TestCase
from django.contrib.auth import get_user_model
from decimal import Decimal

from campaigns.models import Campaign, RewardTier
from donations.models import Donation, RecurringDonation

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
        self.assertEqual(self.donation.payment_method, "khalti")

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

        # NEW: Create donor for testing
        self.donor = User.objects.create_user(
            email="donor2@example.com",
            password="testpass123",
            full_name="Test Donor",
            role="donor",
        )

        # NEW: Authenticate donor
        self.client.force_authenticate(user=self.donor)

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

    def test_default_platform_fee(self):
        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.filter(campaign=self.campaign).latest("created_at")

        self.assertEqual(donation.platform_fee_percent, Decimal("3.00"))
        self.assertEqual(donation.platform_fee_amount, Decimal("30.00"))

    def test_donor_tip_calculation(self):
        self.data["donor_tip_percent"] = "5.00"

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.filter(campaign=self.campaign).latest("created_at")

        self.assertEqual(donation.donor_tip_percent, Decimal("5.00"))
        self.assertEqual(donation.donor_tip_amount, Decimal("50.00"))

    def test_disaster_relief_fee(self):
        self.campaign.is_disaster_relief = True
        self.campaign.save()

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.filter(campaign=self.campaign).latest("created_at")

        self.assertEqual(donation.platform_fee_percent, Decimal("0.00"))
        self.assertEqual(donation.platform_fee_amount, Decimal("0.00"))

    def test_invalid_tip_percentage(self):
        self.data["donor_tip_percent"] = "101.00"

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_organisation_platform_fee(self):
        self.organiser.role = "organisation"
        self.organiser.save()
        self.campaign.refresh_from_db()

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.filter(campaign=self.campaign).latest("created_at")

        self.assertEqual(donation.platform_fee_percent, Decimal("2.00"))
        self.assertEqual(donation.platform_fee_amount, Decimal("20.00"))

    def test_below_minimum_donation(self):
        self.data["amount"] = "50.00"

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_minimum_donation_amount(self):
        self.data["amount"] = "100.00"

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_unauthenticated_donation(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_donation_linked_to_logged_in_donor(self):
        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.get(id=response.data["id"])

        self.assertEqual(donation.donor, self.donor)

    def test_total_payable_amount(self):
        self.data["donor_tip_percent"] = "5.00"

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.get(id=response.data["id"])

        self.assertEqual(donation.total_payable_amount, Decimal("1080.00"))
        self.assertEqual(response.data["total_payable_amount"], "1080.00")

    def test_total_payable_without_tip(self):
        self.data["donor_tip_percent"] = "0.00"

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.get(id=response.data["id"])

        self.assertEqual(donation.total_payable_amount, Decimal("1030.00"))

    def test_total_payable_disaster_relief(self):
        self.campaign.is_disaster_relief = True
        self.campaign.save()

        self.data["donor_tip_percent"] = "5.00"

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.get(id=response.data["id"])

        self.assertEqual(donation.total_payable_amount, Decimal("1050.00"))

    def test_available_reward_tier(self):
        reward = RewardTier.objects.create(
            campaign=self.campaign,
            name="Thank You Gift",
            amount=Decimal("1000.00"),
            quantity_total=5,
        )

        self.data["reward_tier"] = reward.id

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        donation = Donation.objects.get(id=response.data["id"])
        self.assertEqual(donation.reward_tier, reward)

    def test_reward_from_another_campaign(self):
        other_campaign = Campaign.objects.create(
            organiser=self.organiser,
            title="Animal Support",
            story="Supporting animals",
            category="animals",
            funding_model="flexible",
            goal_amount=Decimal("50000.00"),
            status="approved",
        )

        reward = RewardTier.objects.create(
            campaign=other_campaign,
            name="Animal Gift",
            amount=Decimal("1000.00"),
            quantity_total=5,
        )

        self.data["reward_tier"] = reward.id

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("reward_tier", response.data)

    def test_out_of_stock_reward(self):
        reward = RewardTier.objects.create(
            campaign=self.campaign,
            name="Limited Gift",
            amount=Decimal("1000.00"),
            quantity_total=1,
            quantity_claimed=1,
        )

        self.data["reward_tier"] = reward.id

        response = self.client.post(self.url, self.data, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("reward_tier", response.data)


class DonationHistoryReceiptTest(APITestCase):

    def setUp(self):
        self.organiser = User.objects.create_user(
            email="organiser3@example.com",
            password="testpass123",
            full_name="Test Organiser",
            role="individual",
        )

        self.donor = User.objects.create_user(
            email="donor3@example.com",
            password="testpass123",
            full_name="Test Donor",
            role="donor",
        )

        self.other_donor = User.objects.create_user(
            email="otherdonor@example.com",
            password="testpass123",
            full_name="Other Donor",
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
            deadline=timezone.localdate() + timedelta(days=10),
        )

        self.donation = Donation.objects.create(
            donor=self.donor,
            campaign=self.campaign,
            donor_name="Test Donor",
            email="donor3@example.com",
            amount=Decimal("1000.00"),
            status=Donation.Status.SUCCESSFUL,
        )

        self.client.force_authenticate(user=self.donor)

        self.history_url = "/api/donations/my/"
        self.receipt_url = f"/api/donations/{self.donation.id}/receipt/"

    def test_my_donations(self):
        response = self.client.get(self.history_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.donation.id)
        self.assertEqual(
            response.data[0]["campaign_title"],
            self.campaign.title,
        )

    def test_history_excludes_other_donors(self):
        Donation.objects.create(
            donor=self.other_donor,
            campaign=self.campaign,
            donor_name="Other Donor",
            email="otherdonor@example.com",
            amount=Decimal("500.00"),
            status=Donation.Status.SUCCESSFUL,
        )

        response = self.client.get(self.history_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], self.donation.id)

    def test_history_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.history_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_successful_donation_receipt(self):
        response = self.client.get(self.receipt_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.donation.id)
        self.assertEqual(response.data["campaign_title"], self.campaign.title)
        self.assertEqual(response.data["status"], "successful")
        self.assertEqual(
            response.data["transaction_reference"],
            str(self.donation.transaction_reference),
        )

    def test_other_donor_cannot_access_receipt(self):
        self.client.force_authenticate(user=self.other_donor)

        response = self.client.get(self.receipt_url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_pending_donation_has_no_receipt(self):
        self.donation.status = Donation.Status.PENDING
        self.donation.save()

        response = self.client.get(self.receipt_url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_receipt_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.receipt_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class RecurringDonationModelTest(TestCase):

    def setUp(self):
        self.donor = User.objects.create_user(
            email="recurringdonor@test.com",
            password="testpass123",
            full_name="Test Donor",
            role="donor",
        )

        self.organiser = User.objects.create_user(
            email="organiser@test.com",
            password="testpass123",
            full_name="Test Organiser",
            role="organisation",
        )

        self.campaign = Campaign.objects.create(
            organiser=self.organiser,
            title="Test Campaign",
            story="Test campaign story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

    def test_recurring_donation_creation(self):
        donation = RecurringDonation.objects.create(
            donor=self.donor,
            campaign=self.campaign,
            amount=Decimal("500.00"),
            frequency="monthly",
        )

        self.assertEqual(donation.amount, Decimal("500.00"))
        self.assertEqual(donation.frequency, "monthly")
        self.assertEqual(donation.status, "active")
        self.assertEqual(donation.payment_method, "stripe")


class RecurringDonationAPITest(APITestCase):

    def setUp(self):
        self.donor = User.objects.create_user(
            email="recurringapi@test.com",
            password="testpass123",
            full_name="Test Donor",
            role="donor",
        )

        self.organiser = User.objects.create_user(
            email="organiserapi@test.com",
            password="testpass123",
            full_name="Test Organiser",
            role="organisation",
        )

        self.campaign = Campaign.objects.create(
            organiser=self.organiser,
            title="Recurring API Campaign",
            story="Test campaign story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

        self.url = "/api/donations/recurring/create/"

    def test_create_recurring_donation(self):
        self.client.force_authenticate(user=self.donor)

        data = {
            "campaign": self.campaign.id,
            "amount": "500.00",
            "frequency": "monthly",
            "payment_method": "stripe",
        }

        response = self.client.post(self.url, data, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "paused")

        self.assertTrue(
            RecurringDonation.objects.filter(
                donor=self.donor,
                campaign=self.campaign,
            ).exists()
        )

    def test_unauthenticated_user_cannot_create(self):
        data = {
            "campaign": self.campaign.id,
            "amount": "500.00",
            "frequency": "monthly",
            "payment_method": "stripe",
        }

        response = self.client.post(self.url, data, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(RecurringDonation.objects.count(), 0)

    def test_rejects_amount_below_minimum(self):
        self.client.force_authenticate(user=self.donor)

        data = {
            "campaign": self.campaign.id,
            "amount": "0.01",
            "frequency": "monthly",
            "payment_method": "stripe",
        }

        response = self.client.post(self.url, data, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("amount", response.data)
        self.assertEqual(RecurringDonation.objects.count(), 0)

    def test_rejects_unapproved_campaign(self):
        self.client.force_authenticate(user=self.donor)

        self.campaign.status = "pending"
        self.campaign.save()

        data = {
            "campaign": self.campaign.id,
            "amount": "500.00",
            "frequency": "monthly",
            "payment_method": "stripe",
        }

        response = self.client.post(self.url, data, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("campaign", response.data)
        self.assertEqual(RecurringDonation.objects.count(), 0)

    def test_rejects_expired_campaign(self):
        self.client.force_authenticate(user=self.donor)

        self.campaign.deadline = timezone.localdate() - timedelta(days=1)
        self.campaign.save()

        data = {
            "campaign": self.campaign.id,
            "amount": "500.00",
            "frequency": "monthly",
            "payment_method": "stripe",
        }

        response = self.client.post(self.url, data, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("campaign", response.data)
        self.assertEqual(RecurringDonation.objects.count(), 0)

    def test_rejects_invalid_frequency(self):
        self.client.force_authenticate(user=self.donor)

        data = {
            "campaign": self.campaign.id,
            "amount": "500.00",
            "frequency": "daily",
            "payment_method": "stripe",
        }

        response = self.client.post(self.url, data, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("frequency", response.data)
        self.assertEqual(RecurringDonation.objects.count(), 0)
