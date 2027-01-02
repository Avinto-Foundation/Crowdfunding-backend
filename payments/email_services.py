from django.core.mail import send_mail
from django.conf import settings


def send_payment_confirmation_email(donation):

    subject = "FundSpark - Payment Confirmation"

    message = (
        f"Hello {donation.donor_name},\n\n"
        f"Your donation payment has been successful.\n\n"
        f"Campaign: {donation.campaign.title}\n"
        f"Amount: NPR {donation.amount}\n"
        f"Transaction Reference: {donation.transaction_reference}\n\n"
        f"Thank you for supporting FundSpark!\n\n"
        f"Team FundSpark"
    )

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [donation.email],
        fail_silently=False,
    )
