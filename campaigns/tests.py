from datetime import date
from django.contrib.auth import get_user_model
from django.test import TestCase
from .models import Campaign


def make_user(**overrides):
    """Create one organiser user for tests."""
    fields = dict(email="org@test.com", password="pass1234", role="individual")
    fields.update(overrides)
    return get_user_model().objects.create_user(**fields)


def make_campaign(organiser, **overrides):
    """Create one valid campaign for tests."""
    fields = dict(organiser=organiser, title="New laptops for school",
                  story="We need laptops for our students.",
                  category="education", funding_model="all_or_nothing",
                  goal_amount=100000, deadline=date(2026, 2, 1))
    fields.update(overrides)
    return Campaign.objects.create(**fields)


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