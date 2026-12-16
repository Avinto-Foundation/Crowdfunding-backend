from django.urls import path

from .views import KYCMeView, KYCSubmitView

urlpatterns = [
    path("submit/", KYCSubmitView.as_view(), name="kyc-submit"),
    path("me/", KYCMeView.as_view(), name="kyc-me"),
]
