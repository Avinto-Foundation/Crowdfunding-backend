import json
from urllib.request import urlopen
from urllib.error import URLError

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


from urllib.request import Request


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

    except (URLError, TimeoutError, ValueError):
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
