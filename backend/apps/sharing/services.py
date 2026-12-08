"""Server-side authorization and sharing helpers.

Every document metadata, view, download, share, and delete request consults the
live PostgreSQL state here. Permissions are never cached.
"""

from dataclasses import dataclass

from django.http import Http404

from apps.audit.models import AuditLog
from apps.audit.utils import get_client_ip, get_user_agent
from apps.documents.models import Document

from .models import DocumentShare


@dataclass(frozen=True)
class DocumentAccess:
    """Resolved live access permissions for a user on a document."""

    document: Document
    is_owner: bool
    share: DocumentShare | None
    can_view: bool
    can_download: bool


def resolve_document_access(user, document_id, *, lock_document: bool = False) -> DocumentAccess:
    """Resolve current database access for ``user`` on ``document_id``.

    Raises Http404 when the document does not exist or the user has neither
    ownership nor an active share (to prevent disclosing document existence).
    """
    qs = Document.objects.select_related("owner")
    if lock_document:
        qs = qs.select_for_update(of=("self",))

    try:
        document = qs.get(id=document_id)
    except Document.DoesNotExist as exc:
        raise Http404("Document not found.") from exc

    if document.owner_id == user.id:
        return DocumentAccess(
            document=document,
            is_owner=True,
            share=None,
            can_view=True,
            can_download=True,
        )

    active_share = (
        DocumentShare.objects.select_related("granted_by", "shared_with")
        .filter(document=document, shared_with=user, is_active=True)
        .first()
    )
    if active_share is None:
        raise Http404("Document not found.")

    return DocumentAccess(
        document=document,
        is_owner=False,
        share=active_share,
        can_view=True,
        can_download=(active_share.permission == DocumentShare.Permission.DOWNLOAD),
    )


def has_revoked_share(user, document_id) -> Document | None:
    """Return the document if ``user`` previously had a share that is now revoked."""
    revoked = (
        DocumentShare.objects.select_related("document")
        .filter(document_id=document_id, shared_with=user, is_active=False)
        .order_by("-revoked_at", "-updated_at")
        .first()
    )
    return revoked.document if revoked else None


def record_share_access_denied(
    *,
    request,
    actor,
    document: Document,
    reason: str,
    required_permission: str = "",
    current_permission: str = "",
) -> None:
    """Record a SHARE_ACCESS_DENIED audit event safely."""
    django_request = getattr(request, "_request", request)
    metadata = {"reason": reason}
    if required_permission:
        metadata["required_permission"] = required_permission
    if current_permission:
        metadata["current_permission"] = current_permission

    AuditLog.objects.record(
        action=AuditLog.Action.SHARE_ACCESS_DENIED,
        actor=actor,
        document=document,
        metadata=metadata,
        ip_address=get_client_ip(django_request),
        user_agent=get_user_agent(django_request),
    )
