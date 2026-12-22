from django.urls import path

from . import views

urlpatterns = [
    path("campaigns/", views.campaign_list_create),
    path("campaigns/<int:pk>/", views.campaign_detail),
    path("campaigns/<int:pk>/submit/", views.campaign_submit),
    path("my-campaigns/", views.my_campaigns),
]