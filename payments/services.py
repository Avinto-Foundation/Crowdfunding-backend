import base64
import binascii
import hashlib
import hmac

import json
from urllib.request import urlopen
from urllib.error import URLError
from urllib.parse import urlencode

from django.conf import settings
from decimal import Decimal, InvalidOperation


def generate_esewa_signature(total_amount, transaction_uuid):
    message = (
        f"total_amount={total_amount},"
        f"transaction_uuid={transaction_uuid},"
        f"product_code={settings.ESEWA_MERCHANT_ID}"
    )

    signature = hmac.new(
        settings.ESEWA_SECRET_KEY.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).digest()

    return base64.b64encode(signature).decode("utf-8")


def verify_esewa_signature(data):
    required_fields = (
        "transaction_code,status,total_amount,"
        "transaction_uuid,product_code,signed_field_names"
    )

    if not isinstance(data, dict):
        return False

    if data.get("signed_field_names") != required_fields:
        return False

    fields = required_fields.split(",")

    if any(field not in data for field in fields):
        return False

    message = ",".join(f"{field}={data[field]}" for field in fields)

    signature = hmac.new(
        settings.ESEWA_SECRET_KEY.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).digest()

    expected_signature = base64.b64encode(signature).decode("utf-8")
    received_signature = data.get("signature")

    if not isinstance(received_signature, str):
        return False

    return hmac.compare_digest(expected_signature, received_signature)


def validate_esewa_donation(data, donation):
    if data.get("status") != "COMPLETE":
        return False

    if donation.payment_method != "esewa":
        return False

    if data.get("product_code") != settings.ESEWA_MERCHANT_ID:
        return False

    if data.get("transaction_uuid") != str(donation.transaction_reference):
        return False

    try:
        received_amount = Decimal(str(data.get("total_amount")).replace(",", ""))
    except InvalidOperation:
        return False

    if not received_amount.is_finite():
        return False

    return received_amount == donation.total_payable_amount


def check_esewa_payment_status(donation):
    params = {
        "product_code": settings.ESEWA_MERCHANT_ID,
        "total_amount": str(donation.total_payable_amount),
        "transaction_uuid": str(donation.transaction_reference),
    }

    url = f"{settings.ESEWA_STATUS_URL}?{urlencode(params)}"

    try:
        with urlopen(url, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    except (URLError, TimeoutError, ValueError):
        return None


def decode_esewa_response(encoded_data):
    try:
        decoded_data = base64.b64decode(encoded_data, validate=True)
        return json.loads(decoded_data.decode("utf-8"))

    except (binascii.Error, ValueError, UnicodeDecodeError, TypeError):
        return None
