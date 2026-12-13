from django.urls import path

from .views import KYCMeView, KYCSubmitView

urlpatterns = [
    path("submit/", KYCSubmitView.as_view()),
    path("me/", KYCMeView.as_view()),

]
