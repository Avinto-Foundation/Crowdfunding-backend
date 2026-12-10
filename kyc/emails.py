from django.conf import settings
from django.core.mail import send_mail


def send_kyc_rejection_email(kyc):
    """Send an email to the user when their KYC is rejected."""
    print(f"DEBUG 1: called for {kyc.user.email}")

    if not kyc.user.email:
        print("DEBUG 2: no email, returning False")
        return False

    subject = "Your FundSpark KYC verification was rejected"
    message = (
        f"Hello {kyc.user.full_name or 'there'},\n\n"
        f"Your KYC verification was rejected.\n\n"
        f"Reason: {kyc.rejection_reason or 'No reason provided.'}\n\n"
        f"Please log in to FundSpark, update your documents, and resubmit.\n\n"
        f"- The FundSpark team"
    )

    print(f"DEBUG 3: about to call send_mail")
    result = send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [kyc.user.email])
    print(f"DEBUG 4: send_mail returned {result}")
    return True
