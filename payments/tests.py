from django.test import SimpleTestCase, override_settings
from django.conf import settings
from django.core import mail

from .services import (
    send_khalti_payment,
    check_khalti_payment_status,
    create_stripe_checkout_session,
    create_stripe_subscription_session,
)

from django.contrib.auth import get_user_model
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone

from rest_framework.test import APITestCase
from rest_framework import status

from campaigns.models import Campaign, RewardTier
from donations.models import Donation, RecurringDonation

from unittest.mock import patch
from urllib.error import URLError
from types import SimpleNamespace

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

    @override_settings(
        MAILERS={
            "default": {
                "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
            }
        }
    )
    @patch("payments.views.check_khalti_payment_status")
    def test_khalti_confirmation_email_sent_once(self, mock_status):
        self.donation.khalti_pidx = "test-pidx"
        self.donation.save()

        mock_status.return_value = {
            "pidx": "test-pidx",
            "status": "Completed",
            "total_amount": 103000,
        }

        mail.outbox.clear()

        with self.captureOnCommitCallbacks(execute=True):
            for _ in range(2):
                response = self.client.get(
                    "/api/payments/khalti/verify/",
                    {"pidx": "test-pidx"},
                )
                self.assertEqual(response.status_code, 200)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["donor@example.com"])
        self.assertIn("Payment Confirmation", mail.outbox[0].subject)


class StripePaymentTest(APITestCase):

    def setUp(self):
        self.donor = User.objects.create_user(
            email="stripe@example.com",
            password="testpass123",
            full_name="Stripe Donor",
            role="donor",
        )

        self.organiser = User.objects.create_user(
            email="stripeorg@example.com",
            password="testpass123",
            full_name="Stripe Organiser",
            role="individual",
        )

        self.campaign = Campaign.objects.create(
            organiser=self.organiser,
            title="Stripe Test Campaign",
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
            donor_name="Stripe Donor",
            email="stripe@example.com",
            amount=Decimal("1400.00"),
            total_payable_amount=Decimal("1400.00"),
            payment_method="stripe",
            stripe_amount_usd=Decimal("10.00"),
            stripe_session_id="cs_test_123",
        )

    @patch("payments.views.create_stripe_checkout_session")
    def test_initiate_stripe_payment(self, mock_session):
        mock_session.return_value = SimpleNamespace(
            id="cs_test_123",
            url="https://example.com/stripe-checkout",
        )

        self.client.force_authenticate(user=self.donor)

        response = self.client.post(
            f"/api/payments/stripe/initiate/{self.donation.id}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["session_id"], "cs_test_123")
        self.assertEqual(
            response.data["payment_url"],
            "https://example.com/stripe-checkout",
        )

    @patch("payments.views.check_stripe_payment_status")
    def test_verify_stripe_payment(self, mock_status):
        mock_status.return_value = SimpleNamespace(
            id="cs_test_123",
            livemode=False,
            payment_status="paid",
            currency="usd",
            amount_total=1000,
            client_reference_id=str(self.donation.transaction_reference),
        )

        response = self.client.get(
            "/api/payments/stripe/verify/",
            {"session_id": "cs_test_123"},
        )

        self.assertEqual(response.status_code, 200)

        self.donation.refresh_from_db()
        self.assertEqual(
            self.donation.status,
            Donation.Status.SUCCESSFUL,
        )

    @patch("payments.views.check_stripe_payment_status")
    def test_reward_out_of_stock_after_payment(self, mock_status):
        reward = RewardTier.objects.create(
            campaign=self.campaign,
            name="Test Reward",
            amount=Decimal("1000.00"),
            quantity_total=1,
            quantity_claimed=1,
        )
        self.assertEqual(reward.left, 0)

        self.donation.reward_tier = reward
        self.donation.save()

        mock_status.return_value = SimpleNamespace(
            id="cs_test_123",
            livemode=False,
            payment_status="paid",
            currency="usd",
            amount_total=1000,
            client_reference_id=str(self.donation.transaction_reference),
        )

        response = self.client.get(
            "/api/payments/stripe/verify/",
            {"session_id": "cs_test_123"},
        )

        self.assertEqual(response.status_code, 409)

        self.donation.refresh_from_db()
        reward.refresh_from_db()

        self.assertEqual(
            self.donation.status,
            Donation.Status.REFUND_REQUIRED,
        )
        self.assertEqual(reward.quantity_claimed, 1)
        self.assertEqual(reward.left, 0)

    @patch("payments.views.check_stripe_payment_status")
    def test_duplicate_stripe_verification(self, mock_status):
        reward = RewardTier.objects.create(
            campaign=self.campaign,
            name="Test Reward",
            amount=Decimal("1000.00"),
            quantity_total=1,
            quantity_claimed=0,
        )

        self.donation.reward_tier = reward
        self.donation.save()

        mock_status.return_value = SimpleNamespace(
            id="cs_test_123",
            livemode=False,
            payment_status="paid",
            currency="usd",
            amount_total=1000,
            client_reference_id=str(self.donation.transaction_reference),
        )

        for _ in range(2):
            response = self.client.get(
                "/api/payments/stripe/verify/",
                {"session_id": "cs_test_123"},
            )
            self.assertEqual(response.status_code, 200)

        self.donation.refresh_from_db()
        reward.refresh_from_db()

        self.assertEqual(self.donation.status, Donation.Status.SUCCESSFUL)
        self.assertEqual(reward.quantity_claimed, 1)
        self.assertEqual(reward.left, 0)

    @override_settings(
        MAILERS={
            "default": {
                "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
            }
        }
    )
    @patch("payments.views.check_stripe_payment_status")
    def test_confirmation_email_sent_once(self, mock_status):
        mock_status.return_value = SimpleNamespace(
            id="cs_test_123",
            livemode=False,
            payment_status="paid",
            currency="usd",
            amount_total=1000,
            client_reference_id=str(self.donation.transaction_reference),
        )

        mail.outbox.clear()

        with self.captureOnCommitCallbacks(execute=True):
            for _ in range(2):
                response = self.client.get(
                    "/api/payments/stripe/verify/",
                    {"session_id": "cs_test_123"},
                )
                self.assertEqual(response.status_code, 200)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["stripe@example.com"])
        self.assertIn("Payment Confirmation", mail.outbox[0].subject)


class StripeSubscriptionTest(APITestCase):

    def setUp(self):
        self.donor = User.objects.create_user(
            email="subscription@test.com",
            password="testpass123",
            full_name="Test Donor",
            role="donor",
        )

        self.organiser = User.objects.create_user(
            email="suborg@test.com",
            password="testpass123",
            full_name="Test Organiser",
            role="individual",
        )

        self.campaign = Campaign.objects.create(
            organiser=self.organiser,
            title="Subscription Campaign",
            story="Supporting students",
            category="education",
            funding_model="flexible",
            goal_amount=Decimal("50000.00"),
            status="approved",
        )

        self.recurring = RecurringDonation.objects.create(
            donor=self.donor,
            campaign=self.campaign,
            amount=Decimal("1400.00"),
            frequency="monthly",
            payment_method="stripe",
            status="paused",
        )

    @override_settings(STRIPE_SECRET_KEY="sk_test_fake")
    @patch("payments.services.stripe.checkout.Session.create")
    @patch("payments.services.convert_npr_to_usd")
    def test_create_subscription_session(self, mock_convert, mock_session):
        mock_convert.return_value = Decimal("10.00")

        mock_session.return_value = SimpleNamespace(
            id="cs_test_subscription",
            url="https://example.com/subscription",
        )

        session = create_stripe_subscription_session(
            self.recurring,
            "https://example.com/success",
            "https://example.com/cancel",
        )

        self.assertEqual(session.id, "cs_test_subscription")

        kwargs = mock_session.call_args.kwargs

        self.assertEqual(kwargs["mode"], "subscription")

        price = kwargs["line_items"][0]["price_data"]

        self.assertEqual(price["currency"], "usd")
        self.assertEqual(price["unit_amount"], 1000)
        self.assertEqual(price["recurring"]["interval"], "month")

    @patch("payments.views.create_stripe_subscription_session")
    def test_initiate_stripe_subscription(self, mock_session):
        mock_session.return_value = SimpleNamespace(
            id="cs_test_subscription",
            url="https://example.com/subscription",
        )

        self.client.force_authenticate(user=self.donor)

        response = self.client.post(
            f"/api/payments/stripe/subscription/initiate/{self.recurring.id}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["session_id"], "cs_test_subscription")
        self.assertEqual(
            response.data["payment_url"],
            "https://example.com/subscription",
        )

        self.recurring.refresh_from_db()
        self.assertEqual(self.recurring.status, "paused")
        mock_session.assert_called_once()

    @patch("payments.views.create_stripe_subscription_session")
    def test_other_donor_cannot_start_subscription(self, mock_session):
        self.client.force_authenticate(user=self.organiser)

        response = self.client.post(
            f"/api/payments/stripe/subscription/initiate/{self.recurring.id}/"
        )

        self.assertEqual(response.status_code, 404)
        mock_session.assert_not_called()

    @patch("payments.views.create_stripe_subscription_session")
    def test_unauthenticated_cannot_start_subscription(self, mock_session):

        response = self.client.post(
            f"/api/payments/stripe/subscription/initiate/{self.recurring.id}/"
        )

        self.assertEqual(response.status_code, 401)
        mock_session.assert_not_called()

    @patch("payments.views.create_stripe_subscription_session")
    def test_khalti_subscription_cannot_use_stripe(self, mock_session):
        self.recurring.payment_method = "khalti"
        self.recurring.save(update_fields=["payment_method"])

        self.client.force_authenticate(user=self.donor)

        response = self.client.post(
            f"/api/payments/stripe/subscription/initiate/{self.recurring.id}/"
        )

        self.assertEqual(response.status_code, 400)
        mock_session.assert_not_called()

    @patch("payments.views.create_stripe_subscription_session")
    def test_active_subscription_cannot_start_checkout(self, mock_session):
        self.recurring.status = "active"
        self.recurring.save(update_fields=["status"])

        self.client.force_authenticate(user=self.donor)

        response = self.client.post(
            f"/api/payments/stripe/subscription/initiate/{self.recurring.id}/"
        )

        self.assertEqual(response.status_code, 400)
        mock_session.assert_not_called()

    @patch("payments.views.create_stripe_subscription_session")
    def test_existing_subscription_cannot_start_checkout(self, mock_session):
        self.recurring.stripe_subscription_id = "sub_test_123"
        self.recurring.save(update_fields=["stripe_subscription_id"])

        self.client.force_authenticate(user=self.donor)

        response = self.client.post(
            f"/api/payments/stripe/subscription/initiate/{self.recurring.id}/"
        )

        self.assertEqual(response.status_code, 400)
        mock_session.assert_not_called()

    @patch("payments.views.create_stripe_subscription_session")
    def test_checkout_returns_503_when_stripe_fails(self, mock_session):
        mock_session.return_value = None
        self.client.force_authenticate(user=self.donor)

        response = self.client.post(
            f"/api/payments/stripe/subscription/initiate/{self.recurring.id}/"
        )

        self.assertEqual(response.status_code, 503)

        self.recurring.refresh_from_db()
        self.assertEqual(self.recurring.status, "paused")

    @patch("payments.views.check_stripe_payment_status")
    def test_verify_subscription_success(self, mock_check):

        self.recurring.stripe_session_id = "cs_test_subscription"
        self.recurring.stripe_amount_usd = Decimal("10.00")
        self.recurring.save()

        mock_check.return_value = SimpleNamespace(
            id="cs_test_subscription",
            livemode=False,
            payment_status="paid",
            mode="subscription",
            currency="usd",
            amount_total=1000,
            client_reference_id=str(self.recurring.id),
            subscription="sub_test_123",
        )

        response = self.client.get(
            "/api/payments/stripe/subscription/verify/",
            {"session_id": "cs_test_subscription"},
        )

        self.assertEqual(response.status_code, 200)

        self.recurring.refresh_from_db()

        self.assertEqual(self.recurring.status, "active")
        self.assertEqual(
            self.recurring.stripe_subscription_id,
            "sub_test_123",
        )

    def test_verify_subscription_missing_session_id(self):

        response = self.client.get("/api/payments/stripe/subscription/verify/")

        self.assertEqual(response.status_code, 400)

    @patch("payments.views.check_stripe_payment_status")
    def test_verify_subscription_payment_not_completed(self, mock_check):

        self.recurring.stripe_session_id = "cs_test_subscription"
        self.recurring.stripe_amount_usd = Decimal("10.00")
        self.recurring.save()

        mock_check.return_value = SimpleNamespace(
            livemode=False,
            payment_status="unpaid",
        )

        response = self.client.get(
            "/api/payments/stripe/subscription/verify/",
            {"session_id": "cs_test_subscription"},
        )

        self.assertEqual(response.status_code, 400)

        self.recurring.refresh_from_db()
        self.assertEqual(self.recurring.status, "paused")
        self.assertEqual(self.recurring.stripe_subscription_id, "")

    @patch("payments.views.check_stripe_payment_status")
    def test_verify_subscription_amount_mismatch(self, mock_check):

        self.recurring.stripe_session_id = "cs_test_subscription"
        self.recurring.stripe_amount_usd = Decimal("10.00")
        self.recurring.save()

        mock_check.return_value = SimpleNamespace(
            id="cs_test_subscription",
            livemode=False,
            payment_status="paid",
            mode="subscription",
            currency="usd",
            amount_total=2000,
            client_reference_id=str(self.recurring.id),
            subscription="sub_test_123",
        )

        response = self.client.get(
            "/api/payments/stripe/subscription/verify/",
            {"session_id": "cs_test_subscription"},
        )

        self.assertEqual(response.status_code, 400)

        self.recurring.refresh_from_db()
        self.assertEqual(self.recurring.status, "paused")
        self.assertEqual(self.recurring.stripe_subscription_id, "")

    @patch("payments.views.check_stripe_payment_status")
    def test_verify_subscription_stripe_unavailable(self, mock_check):

        self.recurring.stripe_session_id = "cs_test_subscription"
        self.recurring.stripe_amount_usd = Decimal("10.00")
        self.recurring.save()

        mock_check.return_value = None

        response = self.client.get(
            "/api/payments/stripe/subscription/verify/",
            {"session_id": "cs_test_subscription"},
        )

        self.assertEqual(response.status_code, 503)

        self.recurring.refresh_from_db()
        self.assertEqual(self.recurring.status, "paused")
        self.assertEqual(self.recurring.stripe_subscription_id, "")

    @patch("payments.views.check_stripe_payment_status")
    def test_verify_subscription_twice(self, mock_check):

        self.recurring.stripe_session_id = "cs_test_subscription"
        self.recurring.stripe_amount_usd = Decimal("10.00")
        self.recurring.save()

        mock_check.return_value = SimpleNamespace(
            id="cs_test_subscription",
            livemode=False,
            payment_status="paid",
            mode="subscription",
            currency="usd",
            amount_total=1000,
            client_reference_id=str(self.recurring.id),
            subscription="sub_test_123",
        )

        url = "/api/payments/stripe/subscription/verify/"
        params = {"session_id": "cs_test_subscription"}

        first = self.client.get(url, params)
        second = self.client.get(url, params)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)

        self.recurring.refresh_from_db()
        self.assertEqual(self.recurring.status, "active")
        self.assertEqual(
            self.recurring.stripe_subscription_id,
            "sub_test_123",
        )
