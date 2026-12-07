"""URL routing for document management endpoints."""

from django.urls import path

from apps.sharing.views import DocumentShareListCreateView, SharedWithMeListView

from .views import (
    DocumentContentView,
    DocumentDetailView,
    DocumentDownloadView,
    DocumentListView,
    DocumentUploadView,
)

urlpatterns = [
    path("", DocumentListView.as_view(), name="document-list"),
    path("upload/", DocumentUploadView.as_view(), name="document-upload"),
    path("shared-with-me/", SharedWithMeListView.as_view(), name="document-shared-with-me"),
    path("<uuid:document_id>/", DocumentDetailView.as_view(), name="document-detail"),
    path("<uuid:document_id>/content/", DocumentContentView.as_view(), name="document-content"),
    path("<uuid:document_id>/download/", DocumentDownloadView.as_view(), name="document-download"),
    path("<uuid:document_id>/shares/", DocumentShareListCreateView.as_view(), name="document-shares"),
]
