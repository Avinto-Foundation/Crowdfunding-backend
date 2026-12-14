# API tests for post /api/kyc/submit/ and get /api/kyc/me/. 

import base64
import tempfile

from django.test import TestCase,override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from rest_framework.test import APIClient


from accounts.models import User
from kyc.models import KYCVerification


class KYCModelTests(TestCase):
    """Tests for the KYCVerification model logic."""

    def setUp(self):
        """Make one user of each role. Runs before every test."""
        self.individual = User.objects.create_user(
            email="individual@test.com",
            password="Test12345",
            full_name="Test Individual",
            role="individual",
        )
        self.organisation = User.objects.create_user(
            email="org@test.com",
            password="Test12345",
            full_name="Test Org",
            role="organisation",
        )

    def test_default_status_is_pending(self):
        """A new KYC record must start as 'pending'."""
        kyc = KYCVerification.objects.create(user=self.individual)
        self.assertEqual(kyc.status, KYCVerification.Status.PENDING)

    def test_one_kyc_per_user(self):
        """A user cannot have two KYC records."""
        KYCVerification.objects.create(user=self.individual)
        with self.assertRaises(Exception):
            KYCVerification.objects.create(user=self.individual)

    def test_is_individual_property(self):
        """is_individual returns True for a user with role 'individual'."""
        kyc = KYCVerification.objects.create(user=self.individual)
        self.assertTrue(kyc.is_individual)
        self.assertFalse(kyc.is_organisation)

    def test_is_organisation_property(self):
        """is_organisation returns True for a user with role 'organisation'."""
        kyc = KYCVerification.objects.create(user=self.organisation)
        self.assertTrue(kyc.is_organisation)
        self.assertFalse(kyc.is_individual)

    def test_individual_incomplete_without_fields(self):
        """An individual with no fields filled is not complete."""
        kyc = KYCVerification.objects.create(user=self.individual)
        self.assertFalse(kyc.is_complete())

    def test_individual_complete_with_all_fields(self):
        """An individual with id_photo, id_number and phone_verified is complete."""
        kyc = KYCVerification.objects.create(
            user=self.individual,
            id_photo="kyc/id/test.jpg",
            id_number="12345",
            phone_verified=True,
        )
        self.assertTrue(kyc.is_complete())

    def test_individual_incomplete_without_phone(self):
        """Missing phone_verified means not complete, even with photo and number."""
        kyc = KYCVerification.objects.create(
            user=self.individual,
            id_photo="kyc/id/test.jpg",
            id_number="12345",
            phone_verified=False,
        )
        self.assertFalse(kyc.is_complete())

    def test_organisation_incomplete_without_pan(self):
        """An organisation missing PAN is not complete."""
        kyc = KYCVerification.objects.create(
            user=self.organisation,
            organisation_name="Help Nepal",
            registration_certificate="kyc/cert/test.pdf",
            pan_number="",
            pan_document="kyc/pan/test.pdf",
        )
        self.assertFalse(kyc.is_complete())

    def test_organisation_complete_with_all_fields(self):
        """An organisation with all 4 fields is complete."""
        kyc = KYCVerification.objects.create(
            user=self.organisation,
            organisation_name="Help Nepal",
            registration_certificate="kyc/cert/test.pdf",
            pan_number="ABCDE1234F",
            pan_document="kyc/pan/test.pdf",
        )
        self.assertTrue(kyc.is_complete())

    def test_str_method_shows_email_and_status(self):
        """__str__ should return 'email — status'."""
        kyc = KYCVerification.objects.create(user=self.individual)
        self.assertEqual(str(kyc), "individual@test.com — pending")

    def test_rejection_reason_starts_empty(self):
        """A new KYC has an empty rejection_reason."""
        kyc = KYCVerification.objects.create(user=self.individual)
        self.assertEqual(kyc.rejection_reason, "")



# API tests for POST /api/kyc/submit/ and GET /api/kyc/me/


# A tiny 1x1 PNG — the API only accepts real image files
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def photo(name="id.png"):
    return SimpleUploadedFile(name, TINY_PNG, content_type="image/png")


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class KYCAPITests(TestCase):
    """Six simple tests for the two KYC API endpoints."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="sara@test.com",
            password="Test12345",
            full_name="Sara Test",
            role="individual",
        )
        self.client.force_authenticate(user=self.user)

    def data(self):
        return {"id_number": "12-345-67", "id_photo": photo()}

    def test_submit_creates_kyc(self):
        response = self.client.post("/api/kyc/submit/", self.data(), format="multipart")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(KYCVerification.objects.filter(user=self.user).exists())

    def test_submit_without_fields_fails(self):
        response = self.client.post("/api/kyc/submit/", {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_cannot_submit_twice_while_pending(self):
        KYCVerification.objects.create(user=self.user, id_photo=photo(), id_number="1")
        response = self.client.post("/api/kyc/submit/", self.data(), format="multipart")
        self.assertEqual(response.status_code, 400)

    def test_rejected_user_can_resubmit(self):
        KYCVerification.objects.create(
            user=self.user,
            status=KYCVerification.Status.REJECTED,
            rejection_reason="Blurry photo",
            id_photo=photo(),
            id_number="1",
        )
        response = self.client.post("/api/kyc/submit/", self.data(), format="multipart")
        self.assertEqual(response.status_code, 200)
        kyc = KYCVerification.objects.get(user=self.user)
        self.assertEqual(kyc.status, KYCVerification.Status.PENDING)
        self.assertEqual(kyc.rejection_reason, "")

    def test_me_returns_my_kyc(self):
        KYCVerification.objects.create(user=self.user, id_photo=photo(), id_number="1")
        response = self.client.get("/api/kyc/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "pending")

    def test_endpoints_need_login(self):
        self.client.force_authenticate(user=None)
        response = self.client.get("/api/kyc/me/")
        self.assertEqual(response.status_code, 401)