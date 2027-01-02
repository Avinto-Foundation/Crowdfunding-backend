import stripe
import json
from urllib.request import urlopen
from urllib.error import URLError, HTTPError

from django.conf import settings

from urllib.request import Request


def initiate_khalti_payment(donation, return_url, website_url):

    url = f"{settings.KHALTI_API_URL}epayment/initiate/"

    headers = {
        "Authorization": f"Key {settings.KHALTI_SECRET_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "return_url": return_url,
        "website_url": website_url,
        "amount": int(donation.total_payable_amount * 100),
        "purchase_order_id": str(donation.transaction_reference),
        "purchase_order_name": donation.campaign.title,
    }

    return url, headers, payload


def send_khalti_payment(donation, return_url, website_url):
    url, headers, payload = initiate_khalti_payment(donation, return_url, website_url)

    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    except HTTPError as error:
        print("Khalti error:", error.code)
        print("Khalti response:", error.read().decode("utf-8"))
        return None

    except (URLError, TimeoutError, ValueError) as error:
        print("Khalti connection error:", error)
        return None


def check_khalti_payment_status(pidx):
    url = f"{settings.KHALTI_API_URL}epayment/lookup/"

    headers = {
        "Authorization": f"Key {settings.KHALTI_SECRET_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "pidx": pidx,
    }

    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    except (URLError, TimeoutError, ValueError):
        return None


def convert_npr_to_usd(amount_npr):
    from decimal import Decimal, ROUND_HALF_UP
    from core.models import PlatformSettings

    rate = PlatformSettings.load().usd_to_npr_rate

    if rate <= 0:
        raise ValueError("Invalid USD exchange rate.")

    return (Decimal(str(amount_npr)) / rate).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def create_stripe_checkout_session(donation, success_url, cancel_url):

    if not settings.STRIPE_SECRET_KEY:
        return None

    if not settings.STRIPE_SECRET_KEY.startswith("sk_test_"):
        return None

    usd_amount = convert_npr_to_usd(donation.total_payable_amount)

    if usd_amount <= 0:
        return None

    try:
        session = stripe.checkout.Session.create(
            api_key=settings.STRIPE_SECRET_KEY,
            mode="payment",
            payment_method_types=["card"],
            line_items=[
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {
                            "name": donation.campaign.title,
                        },
                        "unit_amount": int(usd_amount * 100),
                    },
                    "quantity": 1,
                }
            ],
            success_url=success_url,
            cancel_url=cancel_url,
            client_reference_id=str(donation.transaction_reference),
        )

        donation.stripe_amount_usd = usd_amount
        donation.stripe_session_id = session.id
        donation.save(update_fields=["stripe_amount_usd", "stripe_session_id"])

        return session

    except stripe.StripeError:
        return None


def check_stripe_payment_status(session_id):

    if not settings.STRIPE_SECRET_KEY:
        return None

    if not settings.STRIPE_SECRET_KEY.startswith("sk_test_"):
        return None

    try:
        session = stripe.checkout.Session.retrieve(
            session_id,
            api_key=settings.STRIPE_SECRET_KEY,
        )

        return session

    except stripe.StripeError:
        return None


def create_stripe_subscription_session(recurring_donation, success_url, cancel_url):
    if not settings.STRIPE_SECRET_KEY:
        return None

    if not settings.STRIPE_SECRET_KEY.startswith("sk_test_"):
        return None

    usd_amount = convert_npr_to_usd(recurring_donation.amount)

    if usd_amount < 1:
        return None

    intervals = {
        "monthly": "month",
        "yearly": "year",
    }

    interval = intervals.get(recurring_donation.frequency)

    if not interval:
        return None

    try:
        session = stripe.checkout.Session.create(
            api_key=settings.STRIPE_SECRET_KEY,
            mode="subscription",
            payment_method_types=["card"],
            line_items=[
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {
                            "name": recurring_donation.campaign.title,
                        },
                        "unit_amount": int(usd_amount * 100),
                        "recurring": {
                            "interval": interval,
                        },
                    },
                    "quantity": 1,
                }
            ],
            success_url=success_url,
            cancel_url=cancel_url,
            client_reference_id=str(recurring_donation.pk),
            subscription_data={
                "metadata": {
                    "recurring_donation_id": str(recurring_donation.pk),
                }
            },
        )

        recurring_donation.stripe_amount_usd = usd_amount
        recurring_donation.save(update_fields=["stripe_amount_usd"])
        return session

    except stripe.StripeError:
        return None
