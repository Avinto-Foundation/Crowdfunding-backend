import base64
import hashlib
import hmac
import json

from django.test import SimpleTestCase, override_settings
from django.conf import settings
from .services import (
    generate_esewa_signature,
    verify_esewa_signature,
    validate_esewa_donation,
    check_esewa_payment_status,
    decode_esewa_response,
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


@override_settings(
    ESEWA_MERCHANT_ID="TEST",
    ESEWA_SECRET_KEY="test-secret",
)
class EsewaSignatureTest(SimpleTestCase):

    def test_generate_esewa_signature(self):
        signature = generate_esewa_signature("1080.00", "test-uuid")

        self.assertEqual(
            signature,
            "NyDbe1iXND5qNg5svc8EMsQr1s/MosBD3phKJkIFll0=",
        )

    def test_verify_valid_esewa_signature(self):
        data = {
            "transaction_code": "TEST123",
            "status": "COMPLETE",
            "total_amount": "1030.00",
            "transaction_uuid": "test-uuid",
            "product_code": "TEST",
            "signed_field_names": (
                "transaction_code,status,total_amount,"
                "transaction_uuid,product_code,signed_field_names"
            ),
        }

        message = ",".join(
            f"{field}={data[field]}" for field in data["signed_field_names"].split(",")
        )

        signature = hmac.new(
            b"test-secret",
            message.encode("utf-8"),
            hashlib.sha256,
        ).digest()

        data["signature"] = base64.b64encode(signature).decode("utf-8")

        self.assertTrue(verify_esewa_signature(data))

        data["total_amount"] = "9999.00"

        self.assertFalse(verify_esewa_signature(data))


class EsewaPaymentInitiationTest(APITestCase):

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
            deadline=timezone.localdate() + timedelta(days=10),
        )

        self.donation = Donation.objects.create(
            donor=self.donor,
            campaign=self.campaign,
            donor_name="Test Donor",
            email="donor@example.com",
            amount=Decimal("1000.00"),
            total_payable_amount=Decimal("1030.00"),
        )

        self.url = f"/api/payments/initiate/{self.donation.id}/"

    def test_initiate_esewa_payment_success(self):
        self.client.force_authenticate(user=self.donor)

        response = self.client.post(self.url, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_amount"], "1030.00")
        self.assertEqual(
            response.data["transaction_uuid"], str(self.donation.transaction_reference)
        )
        self.assertIn("signature", response.data)

    def test_unauthenticated_payment(self):
        response = self.client.post(self.url, format="json")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_cannot_pay_another_donors_donation(self):
        self.client.force_authenticate(user=self.organiser)

        response = self.client.post(self.url, format="json")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_initiate_non_pending_donation(self):
        self.donation.status = Donation.Status.SUCCESSFUL
        self.donation.save()

        self.client.force_authenticate(user=self.donor)

        response = self.client.post(self.url, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_initiate_non_esewa_payment(self):
        self.donation.payment_method = "stripe"
        self.donation.save()

        self.client.force_authenticate(user=self.donor)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 400)

    @override_settings(ESEWA_MERCHANT_ID="TEST")
    def test_valid_esewa_donation(self):
        data = {
            "status": "COMPLETE",
            "product_code": "TEST",
            "transaction_uuid": str(self.donation.transaction_reference),
            "total_amount": "1030.00",
        }

        result = validate_esewa_donation(data, self.donation)

        self.assertTrue(result)

    @override_settings(ESEWA_MERCHANT_ID="TEST")
    def test_reject_invalid_esewa_donation_details(self):
        data = {
            "status": "COMPLETE",
            "product_code": "TEST",
            "transaction_uuid": str(self.donation.transaction_reference),
            "total_amount": "1030.00",
        }

        data["total_amount"] = "9999.00"
        self.assertFalse(validate_esewa_donation(data, self.donation))
        data["total_amount"] = "1030.00"

        data["transaction_uuid"] = "wrong-uuid"
        self.assertFalse(validate_esewa_donation(data, self.donation))
        data["transaction_uuid"] = str(self.donation.transaction_reference)

        data["product_code"] = "WRONG"
        self.assertFalse(validate_esewa_donation(data, self.donation))

    @override_settings(ESEWA_MERCHANT_ID="TEST")
    def test_reject_invalid_status_and_method(self):
        data = {
            "status": "COMPLETE",
            "product_code": "TEST",
            "transaction_uuid": str(self.donation.transaction_reference),
            "total_amount": "1030.00",
        }

        data["status"] = "PENDING"
        self.assertFalse(validate_esewa_donation(data, self.donation))

        data["status"] = "COMPLETE"
        self.donation.payment_method = "stripe"
        self.assertFalse(validate_esewa_donation(data, self.donation))

    @override_settings(ESEWA_MERCHANT_ID="TEST")
    @patch("payments.services.urlopen")
    def test_esewa_status_complete(self, mock_urlopen):
        mock_response = mock_urlopen.return_value.__enter__.return_value

        mock_response.read.return_value = b'{"status": "COMPLETE"}'

        result = check_esewa_payment_status(self.donation)

        self.assertEqual(result["status"], "COMPLETE")
        mock_urlopen.assert_called_once()

    @override_settings(ESEWA_MERCHANT_ID="TEST")
    @patch("payments.services.urlopen")
    def test_esewa_status_network_error(self, mock_urlopen):
        mock_urlopen.side_effect = URLError("Network unavailable")

        result = check_esewa_payment_status(self.donation)

        self.assertIsNone(result)
        mock_urlopen.assert_called_once()

    def test_decode_esewa_response(self):
        data = {"status": "COMPLETE", "transaction_uuid": "test-123"}

        encoded_data = base64.b64encode(json.dumps(data).encode("utf-8")).decode(
            "utf-8"
        )

        result = decode_esewa_response(encoded_data)

        self.assertEqual(result, data)

    def test_decode_esewa_invalid_data(self):
        invalid_data = "invalid-base64!!!"

        result = decode_esewa_response(invalid_data)

        self.assertIsNone(result)

    def test_esewa_success_invalid_callback(self):
        response = self.client.get(
            "/api/payments/esewa/success/", {"data": "invalid-base64!!!"}
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "Invalid callback data.")

    @override_settings(
        ESEWA_SECRET_KEY="test-secret",
        ESEWA_MERCHANT_ID="TEST",
    )
    @patch("payments.views.check_esewa_payment_status")
    def test_esewa_success_valid_callback(self, mock_status):
        data = {
            "transaction_code": "TEST123",
            "status": "COMPLETE",
            "total_amount": "1030.00",
            "transaction_uuid": str(self.donation.transaction_reference),
            "product_code": "TEST",
            "signed_field_names": (
                "transaction_code,status,total_amount,"
                "transaction_uuid,product_code,signed_field_names"
            ),
        }

        fields = data["signed_field_names"].split(",")
        message = ",".join(f"{field}={data[field]}" for field in fields)

        signature = hmac.new(
            settings.ESEWA_SECRET_KEY.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).digest()

        data["signature"] = base64.b64encode(signature).decode("utf-8")

        encoded_data = base64.b64encode(json.dumps(data).encode("utf-8")).decode(
            "utf-8"
        )

        mock_status.return_value = {
            "status": "COMPLETE",
            "total_amount": "1030.00",
            "transaction_uuid": str(self.donation.transaction_reference),
            "product_code": "TEST",
        }

        response = self.client.get(
            "/api/payments/esewa/success/", {"data": encoded_data}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["message"], "Payment confirmed.")
        self.donation.refresh_from_db()
        self.assertEqual(self.donation.status, Donation.Status.SUCCESSFUL)
        second_response = self.client.get(
            "/api/payments/esewa/success/", {"data": encoded_data}
        )

        self.assertEqual(second_response.status_code, 200)

        self.donation.refresh_from_db()

        self.assertEqual(self.donation.status, Donation.Status.SUCCESSFUL)

    @override_settings(
        ESEWA_SECRET_KEY="test-secret",
        ESEWA_MERCHANT_ID="TEST",
    )
    @patch("payments.views.check_esewa_payment_status")
    def test_esewa_success_status_unavailable(self, mock_status):
        data = {
            "transaction_code": "TEST123",
            "status": "COMPLETE",
            "total_amount": "1030.00",
            "transaction_uuid": str(self.donation.transaction_reference),
            "product_code": "TEST",
            "signed_field_names": (
                "transaction_code,status,total_amount,"
                "transaction_uuid,product_code,signed_field_names"
            ),
        }

        fields = data["signed_field_names"].split(",")
        message = ",".join(f"{field}={data[field]}" for field in fields)

        signature = hmac.new(
            settings.ESEWA_SECRET_KEY.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).digest()

        data["signature"] = base64.b64encode(signature).decode("utf-8")

        encoded_data = base64.b64encode(json.dumps(data).encode("utf-8")).decode(
            "utf-8"
        )

        mock_status.return_value = None

        response = self.client.get(
            "/api/payments/esewa/success/", {"data": encoded_data}
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["error"], "Unable to confirm payment.")

    def test_esewa_success_invalid_amount(self):
        data = {
            "transaction_code": "TEST123",
            "status": "COMPLETE",
            "total_amount": "500.00",
            "transaction_uuid": str(self.donation.transaction_reference),
            "product_code": "TEST",
            "signed_field_names": (
                "transaction_code,status,total_amount,"
                "transaction_uuid,product_code,signed_field_names"
            ),
        }

        fields = data["signed_field_names"].split(",")
        message = ",".join(f"{field}={data[field]}" for field in fields)

        signature = hmac.new(
            settings.ESEWA_SECRET_KEY.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).digest()

        data["signature"] = base64.b64encode(signature).decode("utf-8")

        encoded_data = base64.b64encode(json.dumps(data).encode("utf-8")).decode(
            "utf-8"
        )

        response = self.client.get(
            "/api/payments/esewa/success/", {"data": encoded_data}
        )

        self.assertEqual(response.status_code, 400)

    @override_settings(
        ESEWA_SECRET_KEY="test-secret",
        ESEWA_MERCHANT_ID="TEST",
    )
    def test_esewa_success_invalid_merchant(self):
        data = {
            "transaction_code": "TEST123",
            "status": "COMPLETE",
            "total_amount": "1030.00",
            "transaction_uuid": str(self.donation.transaction_reference),
            "product_code": "WRONG_MERCHANT",
            "signed_field_names": (
                "transaction_code,status,total_amount,"
                "transaction_uuid,product_code,signed_field_names"
            ),
        }

        fields = data["signed_field_names"].split(",")
        message = ",".join(f"{field}={data[field]}" for field in fields)

        signature = hmac.new(
            settings.ESEWA_SECRET_KEY.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).digest()

        data["signature"] = base64.b64encode(signature).decode("utf-8")

        encoded_data = base64.b64encode(json.dumps(data).encode("utf-8")).decode(
            "utf-8"
        )

        response = self.client.get(
            "/api/payments/esewa/success/", {"data": encoded_data}
        )

        self.assertEqual(response.status_code, 400)

    def test_esewa_success_invalid_signature(self):
        data = {"signature": "invalid-signature"}

        encoded_data = base64.b64encode(json.dumps(data).encode("utf-8")).decode(
            "utf-8"
        )

        response = self.client.get(
            "/api/payments/esewa/success/", {"data": encoded_data}
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "Invalid signature.")
