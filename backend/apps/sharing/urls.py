"""URL routing for standalone share management endpoints."""

from django.urls import path

from .views import DocumentShareDetailView

urlpatterns = [
    path("<uuid:share_id>/", DocumentShareDetailView.as_view(), name="share-detail"),
]
