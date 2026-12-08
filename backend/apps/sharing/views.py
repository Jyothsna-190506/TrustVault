"""Views for owner-only document sharing, permission updates, revocation, and recipient listing."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.audit.utils import get_client_ip, get_user_agent
from apps.documents.models import Document
from apps.documents.pagination import DocumentPagination

from .models import DocumentShare
from .serializers import (
    CreateShareSerializer,
    DocumentShareSerializer,
    SharedWithMeItemSerializer,
    UpdateSharePermissionSerializer,
)
from .services import (
    has_revoked_share,
    record_share_access_denied,
    resolve_document_access,
)

User = get_user_model()


def _require_owned_document(request, document_id, *, lock_document: bool = False) -> Document:
    """Return Document if request.user is owner; 403 if recipient, 404 otherwise."""
    try:
        access = resolve_document_access(request.user, document_id, lock_document=lock_document)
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

    if not access.is_owner:
        record_share_access_denied(
            request=request,
            actor=request.user,
            document=access.document,
            reason="non_owner_share_management",
            required_permission="OWNER",
            current_permission=access.share.permission if access.share else "",
        )
        raise PermissionDenied("Only the document owner can manage sharing for this document.")

    return access.document


@method_decorator(csrf_protect, name="dispatch")
class DocumentShareListCreateView(APIView):
    """Lists active shares or creates a new share for an owned document."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document = _require_owned_document(request, document_id)
        shares = (
            DocumentShare.objects.filter(document=document, is_active=True)
            .select_related("document", "shared_with")
            .order_by("-created_at")
        )
        return Response(DocumentShareSerializer(shares, many=True).data, status=status.HTTP_200_OK)

    def post(self, request, document_id):
        serializer = CreateShareSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        recipient_email = serializer.validated_data["recipient_email"]
        permission = serializer.validated_data["permission"]

        django_request = request._request
        try:
            with transaction.atomic():
                AuditLog.objects.acquire_chain_lock()
                locked_doc = _require_owned_document(request, document_id, lock_document=True)

                recipient = User.objects.filter(
                    email__iexact=recipient_email, is_active=True
                ).first()
                if recipient is None:
                    raise ValidationError(
                        {"recipient_email": ["No registered active user found with this email address."]}
                    )

                if recipient.id == request.user.id:
                    raise ValidationError(
                        {"recipient_email": ["You cannot share a document with yourself."]}
                    )

                if DocumentShare.objects.filter(
                    document=locked_doc,
                    shared_with=recipient,
                    is_active=True,
                ).exists():
                    return Response(
                        {"detail": "This document is already actively shared with that user."},
                        status=status.HTTP_409_CONFLICT,
                    )

                share = DocumentShare.objects.create(
                    document=locked_doc,
                    shared_with=recipient,
                    granted_by=request.user,
                    permission=permission,
                    is_active=True,
                )
                AuditLog.objects.record(
                    action=AuditLog.Action.DOCUMENT_SHARED,
                    actor=request.user,
                    document=locked_doc,
                    target_user=recipient,
                    metadata={
                        "share_id": str(share.id),
                        "permission": permission,
                    },
                    ip_address=get_client_ip(django_request),
                    user_agent=get_user_agent(django_request),
                )
        except IntegrityError:
            return Response(
                {"detail": "This document is already actively shared with that user."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(DocumentShareSerializer(share).data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class DocumentShareDetailView(APIView):
    """Allows the document owner to update share permissions or revoke access immediately."""

    permission_classes = [IsAuthenticated]

    def _get_owner_share(self, request, share_id) -> DocumentShare:
        share = (
            DocumentShare.objects.select_related("document", "document__owner", "shared_with")
            .filter(id=share_id)
            .first()
        )
        if share is None:
            raise Http404("Share not found.")

        if share.document.owner_id != request.user.id:
            if share.shared_with_id == request.user.id:
                record_share_access_denied(
                    request=request,
                    actor=request.user,
                    document=share.document,
                    reason="recipient_attempted_share_modification",
                    required_permission="OWNER",
                    current_permission=share.permission if share.is_active else "REVOKED",
                )
                if share.is_active:
                    raise PermissionDenied("Only the document owner can modify sharing records.")
            raise Http404("Share not found.")

        return share

    def patch(self, request, share_id):
        owner_share = self._get_owner_share(request, share_id)
        serializer = UpdateSharePermissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_permission = serializer.validated_data["permission"]

        django_request = request._request
        with transaction.atomic():
            AuditLog.objects.acquire_chain_lock()
            share = (
                DocumentShare.objects.select_for_update(of=("self",))
                .select_related("document", "shared_with")
                .get(id=owner_share.id)
            )
            if not share.is_active:
                raise ValidationError({"detail": "Cannot modify a revoked share."})

            old_permission = share.permission
            if old_permission != new_permission:
                share.permission = new_permission
                share.save(update_fields=["permission", "updated_at"])
                AuditLog.objects.record(
                    action=AuditLog.Action.DOCUMENT_SHARE_PERMISSION_CHANGED,
                    actor=request.user,
                    document=share.document,
                    target_user=share.shared_with,
                    metadata={
                        "share_id": str(share.id),
                        "old_permission": old_permission,
                        "new_permission": new_permission,
                    },
                    ip_address=get_client_ip(django_request),
                    user_agent=get_user_agent(django_request),
                )

        return Response(DocumentShareSerializer(share).data, status=status.HTTP_200_OK)

    def delete(self, request, share_id):
        owner_share = self._get_owner_share(request, share_id)
        django_request = request._request

        with transaction.atomic():
            AuditLog.objects.acquire_chain_lock()
            share = (
                DocumentShare.objects.select_for_update(of=("self",))
                .select_related("document", "shared_with")
                .get(id=owner_share.id)
            )
            if not share.is_active:
                raise ValidationError({"detail": "This share has already been revoked."})

            share.is_active = False
            share.revoked_at = timezone.now()
            share.revoked_by = request.user
            share.save(update_fields=["is_active", "revoked_at", "revoked_by", "updated_at"])

            AuditLog.objects.record(
                action=AuditLog.Action.DOCUMENT_SHARE_REVOKED,
                actor=request.user,
                document=share.document,
                target_user=share.shared_with,
                metadata={
                    "share_id": str(share.id),
                    "permission_at_revocation": share.permission,
                },
                ip_address=get_client_ip(django_request),
                user_agent=get_user_agent(django_request),
            )

        return Response(
            {
                "detail": "Share access revoked immediately.",
                "share": DocumentShareSerializer(share).data,
            },
            status=status.HTTP_200_OK,
        )


class SharedWithMeListView(APIView):
    """Lists paginated documents actively shared with the authenticated user."""

    permission_classes = [IsAuthenticated]
    pagination_class = DocumentPagination

    def get(self, request):
        queryset = (
            DocumentShare.objects.filter(shared_with=request.user, is_active=True)
            .select_related("document", "granted_by")
            .order_by("-created_at")
        )
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = SharedWithMeItemSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)
