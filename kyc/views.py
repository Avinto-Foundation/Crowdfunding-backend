from django.shortcuts import render

# Create your views here.
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import RetrieveAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import KYCVerification
from .serializers import KYCSerializer


class KYCSubmitView(APIView):
    """POST /api/kyc/submit/ — create or resubmit KYC."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        # Try to get the user's existing KYC record
        kyc = KYCVerification.objects.filter(user=request.user).first()

        if kyc is None:
            # No record yet — create a new one
            serializer = KYCSerializer(data=request.data, context={"request": request})
            serializer.is_valid(raise_exception=True)
            kyc = serializer.save(user=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        # Record exists — check if we can resubmit
        if kyc.status == KYCVerification.Status.PENDING:
            return Response(
                {"detail": "Your KYC is already pending review. Please wait."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if kyc.status == KYCVerification.Status.APPROVED:
            return Response(
                {"detail": "Your KYC is already approved. You cannot resubmit."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Status is REJECTED — allow resubmit, reset status to pending
        serializer = KYCSerializer(kyc, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        kyc = serializer.save()
        # Reset the status and clear the old rejection reason
        kyc.status = KYCVerification.Status.PENDING
        kyc.rejection_reason = ""
        kyc.reviewed_at = None
        kyc.reviewed_by = None
        kyc.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class KYCMeView(RetrieveAPIView):
    """GET /api/kyc/me/ — view the current user's KYC status."""

    serializer_class = KYCSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        # Return the user's KYC record, or None (404 would be confusing here)
        return get_object_or_404(KYCVerification, user=self.request.user)