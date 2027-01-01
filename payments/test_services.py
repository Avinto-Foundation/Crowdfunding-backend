import json

from unittest.mock import patch
from django.test import SimpleTestCase

from urllib.error import URLError
from payments.services import send_khalti_payment

from payments.services import (
    send_khalti_payment,
    check_khalti_payment_status,
)


class KhaltiServiceTest(SimpleTestCase):

    @patch("payments.services.urlopen")
    @patch("builtins.print")
    def test_khalti_connection_timeout(self, mock_print, mock_urlopen):

        mock_urlopen.side_effect = URLError("Connection timed out")

        result = send_khalti_payment(
            donation=self.get_donation(),
            return_url="http://localhost:5173/payment/return",
            website_url="http://localhost:5173",
        )

        self.assertIsNone(result)

    def get_donation(self):
        from unittest.mock import MagicMock
        from decimal import Decimal

        donation = MagicMock()
        donation.total_payable_amount = Decimal("100.00")
        donation.transaction_reference = "test-123"
        donation.campaign.title = "Test Campaign"

        return donation

    @patch("payments.services.urlopen")
    def test_khalti_payment_success(self, mock_urlopen):

        mock_response = {
            "pidx": "test-pidx-123",
            "payment_url": "https://test.khalti.com/payment",
            "expires_in": 1800,
        }

        mock_urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(
            mock_response
        ).encode("utf-8")

        result = send_khalti_payment(
            donation=self.get_donation(),
            return_url="http://localhost:5173/payment/return",
            website_url="http://localhost:5173",
        )

        self.assertEqual(result["pidx"], "test-pidx-123")
        self.assertEqual(result["payment_url"], "https://test.khalti.com/payment")

    @patch("payments.services.urlopen")
    def test_khalti_payment_status(self, mock_urlopen):

        mock_response = {
            "pidx": "test-pidx-123",
            "status": "Completed",
            "total_amount": 10000,
        }

        mock_urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(
            mock_response
        ).encode("utf-8")

        result = check_khalti_payment_status("test-pidx-123")

        self.assertEqual(result["status"], "Completed")
        self.assertEqual(result["total_amount"], 10000)
