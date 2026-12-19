
from django.test import TestCase, RequestFactory
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.http import HttpResponse
from unittest.mock import patch

from .models import Campaign
from .admin import CampaignAdmin


User = get_user_model()


class CampaignAdminTests(TestCase):

    def setUp(self):
        # Create an admin user for testing.
        self.admin_user = User.objects.create_superuser(
            email="admin@example.com",
            password="testpassword123",
            full_name="Test Admin",
        )

        # Create the admin object.
        self.model_admin = CampaignAdmin(Campaign, admin.site)

        # Create a request factory.
        self.factory = RequestFactory()

        # Create a normal admin request.
        self.request = self.factory.get("/admin/")
        self.request.user = self.admin_user

    def create_campaign(
        self,
        title,
        status="pending",
        is_disaster_relief=False,
    ):
        # Helper method to create test campaigns.
        return Campaign.objects.create(
            organiser=self.admin_user,
            title=title,
            story="This is a test campaign.",
            category="education",
            funding_model="keep_what_you_raise",
            goal_amount="1000.00",
            status=status,
            is_disaster_relief=is_disaster_relief,
        )

    def test_normal_approval_approves_only_normal_pending_campaigns(self):

        normal = self.create_campaign(
            "Education Campaign"
        )

        disaster = self.create_campaign(
            "Disaster Campaign",
            is_disaster_relief=True,
        )

        draft = self.create_campaign(
            "Draft Campaign",
            status="draft",
        )

        queryset = Campaign.objects.filter(
            id__in=[normal.id, disaster.id, draft.id]
        )

        with patch.object(self.model_admin, "message_user"):
            self.model_admin.approve_selected(
                self.request,
                queryset,
            )

        normal.refresh_from_db()
        disaster.refresh_from_db()
        draft.refresh_from_db()

        self.assertEqual(normal.status, "approved")
        self.assertEqual(disaster.status, "pending")
        self.assertEqual(draft.status, "draft")

    def test_disaster_relief_approval_approves_only_pending_disaster_campaigns(self):

        disaster = self.create_campaign(
            "Disaster Campaign",
            is_disaster_relief=True,
        )

        normal = self.create_campaign(
            "Normal Campaign",
        )

        rejected_disaster = self.create_campaign(
            "Rejected Disaster Campaign",
            status="rejected",
            is_disaster_relief=True,
        )

        queryset = Campaign.objects.filter(
            id__in=[
                disaster.id,
                normal.id,
                rejected_disaster.id,
            ]
        )

        with patch.object(self.model_admin, "message_user"):
            self.model_admin.approve_disaster_relief(
                self.request,
                queryset,
            )

        disaster.refresh_from_db()
        normal.refresh_from_db()
        rejected_disaster.refresh_from_db()

        self.assertEqual(disaster.status, "approved")
        self.assertEqual(normal.status, "pending")
        self.assertEqual(rejected_disaster.status, "rejected")

    def test_rejection_saves_reason_for_pending_campaigns_only(self):

        pending = self.create_campaign(
            "Pending Campaign"
        )

        approved = self.create_campaign(
            "Approved Campaign",
            status="approved",
        )

        queryset = Campaign.objects.filter(
            id__in=[pending.id, approved.id]
        )

        request = self.factory.post(
            "/admin/",
            {
                "apply": "Reject",
                "reason": "Insufficient campaign information.",
            },
        )
        request.user = self.admin_user

        with patch.object(self.model_admin, "message_user"):
            self.model_admin.reject_selected(
                request,
                queryset,
            )

        pending.refresh_from_db()
        approved.refresh_from_db()

        self.assertEqual(pending.status, "rejected")
        self.assertEqual(
            pending.rejection_reason,
            "Insufficient campaign information.",
        )
        self.assertEqual(approved.status, "approved")

    def test_rejection_without_reason_does_not_reject_campaign(self):

        campaign = self.create_campaign(
            "Campaign Without Rejection Reason"
        )

        queryset = Campaign.objects.filter(id=campaign.id)

        request = self.factory.post(
            "/admin/",
            {
                "apply": "Reject",
                "reason": "",
            },
        )
        request.user = self.admin_user

        with patch(
            "campaigns.admin.render",
            return_value=HttpResponse("Rejection form"),
        ) as mock_render:

            response = self.model_admin.reject_selected(
                request,
                queryset,
            )

        campaign.refresh_from_db()

        self.assertEqual(campaign.status, "pending")
        self.assertEqual(campaign.rejection_reason, "")
        self.assertEqual(response.status_code, 200)
        mock_render.assert_called_once()

    def test_all_three_actions_are_registered(self):

        actions = self.model_admin.get_actions(self.request)

        self.assertIn("approve_selected", actions)
        self.assertIn("approve_disaster_relief", actions)
        self.assertIn("reject_selected", actions)
