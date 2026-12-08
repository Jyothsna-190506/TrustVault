"""Document upload, metadata listing, secure content retrieval, and deletion views."""

import logging
import uuid
from urllib.parse import quote

from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.utils import get_client_ip, get_user_agent
from apps.sharing.services import (
    has_revoked_share,
    record_share_access_denied,
    resolve_document_access,
)

from .models import Document
from .pagination import DocumentPagination
from .serializers import DocumentMetadataSerializer
from .storage import (
    StorageConfigurationError,
    StorageObjectNotFoundError,
    StorageOperationError,
    get_storage_service,
)
from .validators import (
    INLINE_SAFE_MIME_TYPES,
    sanitize_header_filename,
    validate_and_hash_upload,
)

logger = logging.getLogger(__name__)


def _storage_error_response(exc: Exception) -> Response:
    """Map storage exceptions to safe HTTP responses without leaking internals."""
    if isinstance(exc, StorageConfigurationError):
        return Response(
            {"detail": "Document storage service is not configured."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    if isinstance(exc, StorageObjectNotFoundError):
        return Response(
            {"detail": "Document content could not be found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    return Response(
        {"detail": "Document storage operation failed. Please try again."},
        status=status.HTTP_502_BAD_GATEWAY,
    )


@method_decorator(csrf_protect, name="dispatch")
class DocumentUploadView(APIView):
    """Validates and uploads a private document to Supabase Storage."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        validated = validate_and_hash_upload(request.FILES.get("file"))

        raw_title = (request.data.get("title") or "").strip()
        title = raw_title if raw_title else validated.original_filename
        if len(title) > 255:
            raise ValidationError({"title": ["Title cannot exceed 255 characters."]})

        try:
            storage_service = get_storage_service()
        except StorageConfigurationError as exc:
            return _storage_error_response(exc)

        storage_path = f"{request.user.id}/{uuid.uuid4()}{validated.extension}"

        try:
            storage_service.upload_bytes(
                storage_path=storage_path,
                data=validated.content_bytes,
                content_type=validated.canonical_mime,
            )
        except StorageOperationError as exc:
            return _storage_error_response(exc)

        django_request = request._request
        try:
            with transaction.atomic():
                AuditLog.objects.acquire_chain_lock()
                document = Document.objects.create(
                    owner=request.user,
                    title=title,
                    original_filename=validated.original_filename,
                    storage_bucket=storage_service.bucket,
                    storage_path=storage_path,
                    mime_type=validated.canonical_mime,
                    file_size=validated.file_size,
                    sha256_hash=validated.sha256_hash,
                )
                AuditLog.objects.record(
                    action=AuditLog.Action.DOCUMENT_UPLOADED,
                    actor=request.user,
                    document=document,
                    metadata={
                        "original_filename": document.original_filename,
                        "mime_type": document.mime_type,
                        "file_size": document.file_size,
                        "sha256_hash": document.sha256_hash,
                    },
                    ip_address=get_client_ip(django_request),
                    user_agent=get_user_agent(django_request),
                )
        except Exception:
            try:
                storage_service.delete_object(storage_path)
            except Exception:
                logger.exception(
                    "Failed to clean up storage object %s after DB persistence failure.",
                    storage_path,
                )
            raise

        return Response(
            DocumentMetadataSerializer(document, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class DocumentListView(APIView):
    """Lists paginated metadata for documents owned by the authenticated user."""

    permission_classes = [IsAuthenticated]
    pagination_class = DocumentPagination

    def get(self, request):
        queryset = (
            Document.objects.filter(owner=request.user)
            .annotate(active_share_count=Count("shares", filter=Q(shares__is_active=True)))
            .order_by("-created_at")
        )
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = DocumentMetadataSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)


def _resolve_with_revocation_audit(request, document_id, *, lock_document: bool = False):
    """Resolve live document access and log SHARE_ACCESS_DENIED if a revoked share was used."""
    try:
        return resolve_document_access(request.user, document_id, lock_document=lock_document)
    except Http404:
        revoked_doc = has_revoked_share(request.user, document_id)
        if revoked_doc is not None:
            record_share_access_denied(
                request=request,
                actor=request.user,
                document=revoked_doc,
                reason="share_revoked",
            )
        raise


@method_decorator(csrf_protect, name="dispatch")
class DocumentDetailView(APIView):
    """Retrieves metadata (owner or active recipient) or deletes an owned document."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        access = _resolve_with_revocation_audit(request, document_id)
        serializer = DocumentMetadataSerializer(access.document, context={"access": access})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, document_id):
        try:
            storage_service = get_storage_service()
        except StorageConfigurationError as exc:
            return _storage_error_response(exc)

        django_request = request._request
        try:
            with transaction.atomic():
                AuditLog.objects.acquire_chain_lock()
                access = _resolve_with_revocation_audit(request, document_id, lock_document=True)
                if not access.is_owner:
                    record_share_access_denied(
                        request=request,
                        actor=request.user,
                        document=access.document,
                        reason="non_owner_delete_attempt",
                        required_permission="OWNER",
                        current_permission=access.share.permission if access.share else "",
                    )
                    raise PermissionDenied("Only the document owner can delete this document.")

                document = access.document
                doc_id = document.id
                doc_title = document.title
                original_filename = document.original_filename
                sha256_hash = document.sha256_hash
                storage_path = document.storage_path
                storage_bucket = document.storage_bucket

                storage_already_missing = storage_service.delete_object(
                    storage_path=storage_path,
                    bucket=storage_bucket,
                )

                document.delete()
                AuditLog.objects.record(
                    action=AuditLog.Action.DOCUMENT_DELETED,
                    actor=request.user,
                    document=None,
                    document_id_snapshot=doc_id,
                    document_title_snapshot=doc_title,
                    metadata={
                        "original_filename": original_filename,
                        "sha256_hash": sha256_hash,
                        "storage_already_missing": storage_already_missing,
                    },
                    ip_address=get_client_ip(django_request),
                    user_agent=get_user_agent(django_request),
                )
        except StorageOperationError as exc:
            return _storage_error_response(exc)

        return Response(status=status.HTTP_204_NO_CONTENT)


def _serve_document_content(request, document_id, *, force_download: bool = False):
    """Authorize and proxy private document bytes for viewing or downloading."""
    access = _resolve_with_revocation_audit(request, document_id)
    document = access.document

    if force_download:
        wants_download = True
    else:
        disposition_param = (request.query_params.get("disposition") or "inline").strip().lower()
        if disposition_param not in {"inline", "attachment"}:
            raise ValidationError({"disposition": ["Disposition must be 'inline' or 'attachment'."]})
        download_flag = (request.query_params.get("download") or "").strip().lower()
        wants_download = download_flag in {"1", "true", "yes"} or disposition_param == "attachment"

    if wants_download and not access.can_download:
        record_share_access_denied(
            request=request,
            actor=request.user,
            document=document,
            reason="download_requires_download_permission",
            required_permission="DOWNLOAD",
            current_permission=access.share.permission if access.share else "",
        )
        raise PermissionDenied("You only have VIEW permission for this document.")

    if not wants_download and document.mime_type not in INLINE_SAFE_MIME_TYPES:
        if not access.can_download:
            record_share_access_denied(
                request=request,
                actor=request.user,
                document=document,
                reason="inline_preview_unsupported_for_view_only",
                required_permission="DOWNLOAD",
                current_permission=access.share.permission if access.share else "",
            )
            raise PermissionDenied(
                "This file format cannot be previewed inline and requires DOWNLOAD permission."
            )
        effective_disposition = "attachment"
    else:
        effective_disposition = "attachment" if wants_download else "inline"

    try:
        storage_service = get_storage_service()
        content = storage_service.download_bytes(
            storage_path=document.storage_path,
            bucket=document.storage_bucket,
        )
    except (StorageConfigurationError, StorageObjectNotFoundError, StorageOperationError) as exc:
        return _storage_error_response(exc)

    if access.is_owner:
        audit_action = (
            AuditLog.Action.DOCUMENT_DOWNLOADED
            if effective_disposition == "attachment"
            else AuditLog.Action.DOCUMENT_VIEWED
        )
    else:
        audit_action = (
            AuditLog.Action.SHARED_DOCUMENT_DOWNLOADED
            if effective_disposition == "attachment"
            else AuditLog.Action.SHARED_DOCUMENT_VIEWED
        )

    audit_metadata = {
        "disposition": effective_disposition,
        "mime_type": document.mime_type,
        "file_size": document.file_size,
    }
    if access.share is not None:
        audit_metadata["share_id"] = str(access.share.id)
        audit_metadata["permission"] = access.share.permission

    django_request = request._request
    AuditLog.objects.record(
        action=audit_action,
        actor=request.user,
        document=document,
        metadata=audit_metadata,
        ip_address=get_client_ip(django_request),
        user_agent=get_user_agent(django_request),
    )

    response_content_type = (
        "text/plain; charset=utf-8" if document.mime_type == "text/plain" else document.mime_type
    )
    ascii_name = sanitize_header_filename(document.original_filename)
    utf8_name = quote(document.original_filename, safe="")

    response = HttpResponse(content, content_type=response_content_type)
    response["Content-Disposition"] = (
        f'{effective_disposition}; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}'
    )
    response["Content-Length"] = str(len(content))
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    return response


class DocumentContentView(APIView):
    """Proxies private document bytes for inline viewing (or owner/DOWNLOAD attachment)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        return _serve_document_content(request, document_id, force_download=False)


class DocumentDownloadView(APIView):
    """Dedicated download endpoint verifying owner or active DOWNLOAD permission."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        return _serve_document_content(request, document_id, force_download=True)
