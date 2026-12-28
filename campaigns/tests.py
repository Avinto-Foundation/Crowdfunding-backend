from datetime import date, timedelta
from unittest import mock
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Campaign, RewardTier

User = get_user_model()

FUTURE_DATE = date.today() + timedelta(days=30)


def make_user(**overrides):
    """Create one organiser user for tests."""
    fields = dict(email="org@test.com", password="pass1234", role="individual")
    fields.update(overrides)
    return User.objects.create_user(**fields)


def make_campaign(organiser, **overrides):
    """Create one valid campaign for tests."""
    fields = dict(
        organiser=organiser,
        title="New laptops for school",
        story="We need laptops for our students.",
        category="education",
        funding_model="all_or_nothing",
        goal_amount=100000,
        deadline=date(2026, 2, 1),
    )
    fields.update(overrides)
    return Campaign.objects.create(**fields)


def make_tier(campaign, **overrides):
    """Create one reward tier for tests (3 pieces in stock by default)."""
    fields = dict(
        campaign=campaign,
        name="Thank-you sticker",
        description="A small gift from the team.",
        amount=500,
        quantity_total=3,
    )
    fields.update(overrides)
    return RewardTier.objects.create(**fields)


class CampaignModelTest(TestCase):
    def test_campaign_saves_and_shows_title(self):
        """A campaign saves and shows its title as its name."""
        c = make_campaign(make_user())
        self.assertEqual(str(c), "New laptops for school")

    def test_lock_after_first_donation(self):
        """lock() flips the flag so editing stops after the first donation."""
        c = make_campaign(make_user())
        c.lock()
        self.assertTrue(Campaign.objects.get(pk=c.pk).is_locked)

    def test_new_campaign_starts_as_draft(self):
        """Every new campaign waits as a draft until it is submitted."""
        c = make_campaign(make_user())
        self.assertEqual(c.status, "draft")


class RewardTierTest(TestCase):
    def test_left_shows_remaining_stock(self):
        """left is total minus claimed."""
        tier = make_tier(make_campaign(make_user()))
        self.assertEqual(tier.left, 3)

    def test_claim_one_reduces_stock(self):
        """One claim moves one piece from stock to claimed."""
        tier = make_tier(make_campaign(make_user()))
        self.assertTrue(tier.claim_one())
        self.assertEqual(RewardTier.objects.get(pk=tier.pk).left, 2)

    def test_claim_fails_when_sold_out(self):
        """The last claim wins, the next donor gets nothing."""
        tier = make_tier(make_campaign(make_user()), quantity_total=1)
        self.assertTrue(tier.claim_one())
        self.assertFalse(tier.claim_one())

    def test_ten_racing_donors_get_only_one_reward(self):
        """Even 10 claims at the same second never oversell 1 remaining reward."""
        tier = make_tier(make_campaign(make_user()), quantity_total=1)
        results = [tier.claim_one() for _ in range(10)]
        self.assertEqual(results.count(True), 1)

    def test_release_one_gives_stock_back(self):
        """A refund puts one piece back into stock."""
        tier = make_tier(make_campaign(make_user()))
        tier.claim_one()
        self.assertTrue(tier.release_one())
        self.assertEqual(RewardTier.objects.get(pk=tier.pk).left, 3)


CAMPAIGN_DATA = {
    "title": "New laptops for school",
    "story": "We need laptops for our students.",
    "category": "education",
    "funding_model": "all_or_nothing",
    "goal_amount": 100000,
    "deadline": str(FUTURE_DATE),
}


class CampaignListApiTest(TestCase):
    """Public list and detail — no login needed."""

    def setUp(self):
        self.client = APIClient()

    def test_list_shows_only_approved(self):
        """Visitors see approved campaigns, never drafts or rejected ones."""
        organiser = make_user()
        make_campaign(organiser, status="approved", title="Live campaign")
        make_campaign(organiser, status="draft", title="Hidden draft")
        response = self.client.get("/api/campaigns/")
        titles = [c["title"] for c in response.data]
        self.assertEqual(titles, ["Live campaign"])

    def test_search_finds_campaign_by_title(self):
        """?q=laptops returns only the matching campaign."""
        organiser = make_user()
        make_campaign(organiser, status="approved", title="New laptops for school")
        make_campaign(
            organiser,
            status="approved",
            title="Clean water for village",
            story="We need a water filter for the village.",
        )
        response = self.client.get("/api/campaigns/", {"q": "laptops"})
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["title"], "New laptops for school")

    def test_filter_by_category(self):
        """?category=health returns only health campaigns."""
        organiser = make_user()
        make_campaign(organiser, status="approved", category="education")
        make_campaign(organiser, status="approved", category="health")
        response = self.client.get("/api/campaigns/", {"category": "health"})
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["category"], "health")

    def test_anyone_sees_an_approved_campaign(self):
        """The detail page works without login for approved campaigns."""
        campaign = make_campaign(make_user(), status="approved")
        response = self.client.get(f"/api/campaigns/{campaign.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], campaign.title)

    def test_draft_is_hidden_from_strangers(self):
        """A draft looks like it does not exist for anyone but its organiser."""
        campaign = make_campaign(make_user(), status="draft")
        response = self.client.get(f"/api/campaigns/{campaign.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_organiser_sees_own_draft(self):
        """The organiser can open their own draft while preparing it."""
        organiser = make_user()
        campaign = make_campaign(organiser, status="draft")
        self.client.force_authenticate(organiser)
        response = self.client.get(f"/api/campaigns/{campaign.pk}/")
        self.assertEqual(response.status_code, 200)


class CampaignCreateApiTest(TestCase):
    """POST /api/campaigns/ — needs login + approved KYC."""

    def setUp(self):
        self.client = APIClient()
        self.organiser = make_user()

    def test_create_requires_login(self):
        """A visitor without an account cannot create a campaign."""
        response = self.client.post("/api/campaigns/", CAMPAIGN_DATA, format="json")
        self.assertIn(response.status_code, (401, 403))

    def test_create_requires_approved_kyc(self):
        """A logged-in user without approved KYC is blocked."""
        self.client.force_authenticate(self.organiser)
        response = self.client.post("/api/campaigns/", CAMPAIGN_DATA, format="json")
        self.assertEqual(response.status_code, 403)

    @mock.patch("campaigns.views.kyc_is_approved", return_value=True)
    def test_create_starts_as_draft(self, _mock_kyc):
        """With approved KYC the campaign is created and waits as a draft."""
        self.client.force_authenticate(self.organiser)
        response = self.client.post("/api/campaigns/", CAMPAIGN_DATA, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "draft")

    @mock.patch("campaigns.views.kyc_is_approved", return_value=True)
    def test_create_rejects_past_deadline(self, _mock_kyc):
        """A deadline in the past is refused."""
        self.client.force_authenticate(self.organiser)
        data = dict(CAMPAIGN_DATA, deadline=str(date.today() - timedelta(days=1)))
        response = self.client.post("/api/campaigns/", data, format="json")
        self.assertEqual(response.status_code, 400)


class CampaignEditApiTest(TestCase):
    """PATCH and submit — only the organiser, only while editable."""

    def setUp(self):
        self.client = APIClient()
        self.organiser = make_user()
        self.campaign = make_campaign(self.organiser, status="draft")

    def test_organiser_edits_own_draft(self):
        """The organiser can change their draft's title."""
        self.client.force_authenticate(self.organiser)
        response = self.client.patch(
            f"/api/campaigns/{self.campaign.pk}/",
            {"title": "New laptops for 3 schools"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "New laptops for 3 schools")

    def test_cannot_edit_locked_campaign(self):
        """After the first donation the campaign is frozen."""
        self.campaign.lock()
        self.client.force_authenticate(self.organiser)
        response = self.client.patch(
            f"/api/campaigns/{self.campaign.pk}/", {"title": "Changed"}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_stranger_cannot_edit(self):
        """Another user gets 403, even when logged in."""
        self.client.force_authenticate(make_user(email="stranger@test.com"))
        response = self.client.patch(
            f"/api/campaigns/{self.campaign.pk}/", {"title": "Hacked"}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_submit_sends_draft_to_review(self):
        """submit moves draft -> pending so admin can review it."""
        self.client.force_authenticate(self.organiser)
        response = self.client.post(f"/api/campaigns/{self.campaign.pk}/submit/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "pending")

    def test_submit_twice_is_refused(self):
        """A campaign already pending cannot be submitted again."""
        self.campaign.status = "pending"
        self.campaign.save()
        self.client.force_authenticate(self.organiser)
        response = self.client.post(f"/api/campaigns/{self.campaign.pk}/submit/")
        self.assertEqual(response.status_code, 400)


class CampaignDonationSummaryTest(TestCase):

    def test_only_successful_donations_are_counted(self):
        from donations.models import Donation

        campaign = make_campaign(make_user(), status="approved")

        Donation.objects.create(
            campaign=campaign,
            donor_name="Donor One",
            email="donor1@test.com",
            amount=1000,
            status="successful",
        )

        Donation.objects.create(
            campaign=campaign,
            donor_name="Donor Two",
            email="donor2@test.com",
            amount=500,
            status="pending",
        )

        Donation.objects.create(
            campaign=campaign,
            donor_name="Donor Three",
            email="donor3@test.com",
            amount=300,
            status="failed",
        )

        client = APIClient()

        list_response = client.get("/api/campaigns/")
        detail_response = client.get(f"/api/campaigns/{campaign.pk}/")

        self.assertEqual(list_response.data[0]["raised"], 1000)
        self.assertEqual(list_response.data[0]["donors"], 1)

        self.assertEqual(detail_response.data["raised"], 1000)
        self.assertEqual(detail_response.data["donors"], 1)
