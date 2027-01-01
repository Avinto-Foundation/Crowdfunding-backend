from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from rest_framework import status

from campaigns.models import Campaign, RewardTier
from donations.models import Donation

User = get_user_model()


class KhaltiPaymentAPITest(APITestCase):

    def test_verify_without_pidx(self):

        response = self.client.get("/api/payments/khalti/verify/")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(response.data["error"], "Payment ID is missing.")

    @patch("payments.views.check_khalti_payment_status")
    def test_verify_success(self, mock_check_status):

        organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
        )

        campaign = Campaign.objects.create(
            organiser=organiser,
            title="Test Campaign",
            story="Test story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

        donation = Donation.objects.create(
            campaign=campaign,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1000.00"),
            payment_method="khalti",
            khalti_pidx="test-pidx-123",
            status=Donation.Status.PENDING,
        )

        mock_check_status.return_value = {
            "pidx": "test-pidx-123",
            "status": "Completed",
            "total_amount": 100000,
        }

        response = self.client.get(
            "/api/payments/khalti/verify/",
            {"pidx": "test-pidx-123"},
        )

        donation.refresh_from_db()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(donation.status, Donation.Status.SUCCESSFUL)

    @patch("payments.views.check_khalti_payment_status")
    def test_verify_amount_mismatch(self, mock_check_status):
        organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
        )

        campaign = Campaign.objects.create(
            organiser=organiser,
            title="Test Campaign",
            story="Test story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

        donation = Donation.objects.create(
            campaign=campaign,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1000.00"),
            payment_method="khalti",
            khalti_pidx="test-pidx-123",
            status=Donation.Status.PENDING,
        )

        mock_check_status.return_value = {
            "pidx": "test-pidx-123",
            "status": "Completed",
            "total_amount": 90000,
        }

        response = self.client.get(
            "/api/payments/khalti/verify/",
            {"pidx": "test-pidx-123"},
        )

        donation.refresh_from_db()

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"], "Payment details mismatch.")
        self.assertEqual(donation.status, Donation.Status.PENDING)

    @patch("payments.views.send_khalti_payment")
    def test_initiate_khalti_success(self, mock_payment):

        organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
        )

        campaign = Campaign.objects.create(
            organiser=organiser,
            title="Test Campaign",
            story="Test story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

        donation = Donation.objects.create(
            campaign=campaign,
            donor_name="Guest Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1000.00"),
            payment_method="khalti",
            status=Donation.Status.PENDING,
        )

        mock_payment.return_value = {
            "pidx": "test-pidx-123",
            "payment_url": "https://example.com/payment",
        }

        response = self.client.post(
            f"/api/payments/khalti/initiate/{donation.id}/",
            {"transaction_reference": str(donation.transaction_reference)},
            format="json",
        )

        donation.refresh_from_db()

        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(donation.khalti_pidx, "test-pidx-123")
        self.assertEqual(
            response.data["payment_url"],
            "https://example.com/payment",
        )

    @patch("payments.views.send_khalti_payment")
    def test_initiate_khalti_failure(self, mock_payment):

        organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
        )

        campaign = Campaign.objects.create(
            organiser=organiser,
            title="Test Campaign",
            story="Test story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

        donation = Donation.objects.create(
            campaign=campaign,
            donor_name="Guest Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1000.00"),
            payment_method="khalti",
            status=Donation.Status.PENDING,
        )

        mock_payment.return_value = None

        response = self.client.post(
            f"/api/payments/khalti/initiate/{donation.id}/",
            {"transaction_reference": str(donation.transaction_reference)},
            format="json",
        )

        donation.refresh_from_db()

        self.assertEqual(
            response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
        self.assertEqual(donation.status, Donation.Status.PENDING)
        self.assertEqual(donation.khalti_pidx, "")

    @patch("payments.views.check_khalti_payment_status")
    def test_reward_stock_after_payment(self, mock_check_status):

        organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
        )

        campaign = Campaign.objects.create(
            organiser=organiser,
            title="Test Campaign",
            story="Test story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

        reward = RewardTier.objects.create(
            campaign=campaign,
            name="Thank You Gift",
            amount=Decimal("1000.00"),
            quantity_total=5,
            quantity_claimed=0,
        )

        donation = Donation.objects.create(
            campaign=campaign,
            reward_tier=reward,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1000.00"),
            payment_method="khalti",
            khalti_pidx="test-pidx-123",
            status=Donation.Status.PENDING,
        )

        mock_check_status.return_value = {
            "pidx": "test-pidx-123",
            "status": "Completed",
            "total_amount": 100000,
        }

        response = self.client.get(
            "/api/payments/khalti/verify/",
            {"pidx": "test-pidx-123"},
        )

        donation.refresh_from_db()
        reward.refresh_from_db()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(donation.status, Donation.Status.SUCCESSFUL)
        self.assertEqual(reward.quantity_claimed, 1)
        self.assertEqual(reward.left, 4)

    @patch("payments.views.check_khalti_payment_status")
    def test_reward_not_claimed_twice(self, mock_check_status):

        organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
        )

        campaign = Campaign.objects.create(
            organiser=organiser,
            title="Test Campaign",
            story="Test story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

        reward = RewardTier.objects.create(
            campaign=campaign,
            name="Thank You Gift",
            amount=Decimal("1000.00"),
            quantity_total=5,
        )

        donation = Donation.objects.create(
            campaign=campaign,
            reward_tier=reward,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1000.00"),
            payment_method="khalti",
            khalti_pidx="test-pidx-123",
            status=Donation.Status.PENDING,
        )

        mock_check_status.return_value = {
            "pidx": "test-pidx-123",
            "status": "Completed",
            "total_amount": 100000,
        }

        for _ in range(2):
            response = self.client.get(
                "/api/payments/khalti/verify/",
                {"pidx": "test-pidx-123"},
            )

            self.assertEqual(response.status_code, status.HTTP_200_OK)

        reward.refresh_from_db()
        donation.refresh_from_db()

        self.assertEqual(reward.quantity_claimed, 1)
        self.assertEqual(reward.left, 4)
        self.assertEqual(donation.status, Donation.Status.SUCCESSFUL)

    @patch("payments.views.check_khalti_payment_status")
    def test_reward_out_of_stock_after_payment(self, mock_check_status):

        organiser = User.objects.create_user(
            email="organiser@example.com",
            password="testpass123",
        )

        campaign = Campaign.objects.create(
            organiser=organiser,
            title="Test Campaign",
            story="Test story",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("5000.00"),
            status="approved",
        )

        reward = RewardTier.objects.create(
            campaign=campaign,
            name="Thank You Gift",
            amount=Decimal("1000.00"),
            quantity_total=1,
            quantity_claimed=1,
        )

        donation = Donation.objects.create(
            campaign=campaign,
            reward_tier=reward,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1000.00"),
            payment_method="khalti",
            khalti_pidx="test-pidx-123",
            status=Donation.Status.PENDING,
        )

        mock_check_status.return_value = {
            "pidx": "test-pidx-123",
            "status": "Completed",
            "total_amount": 100000,
        }

        response = self.client.get(
            "/api/payments/khalti/verify/",
            {"pidx": "test-pidx-123"},
        )

        donation.refresh_from_db()
        reward.refresh_from_db()

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(donation.status, Donation.Status.REFUND_REQUIRED)
        self.assertEqual(reward.quantity_claimed, 1)
        self.assertEqual(reward.left, 0)
