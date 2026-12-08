import hashlib
import json
import uuid

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import connections, models, transaction
from django.utils import timezone


GENESIS_HASH = "0" * 64
AUDIT_CHAIN_LOCK_KEY = 72819465


class AuditLogQuerySet(models.QuerySet):
    """QuerySet that blocks bulk updates and bulk deletes on audit logs."""

    def update(self, **kwargs):
        raise PermissionDenied("AuditLog records are append-only and cannot be updated.")

    def delete(self):
        raise PermissionDenied("AuditLog records are append-only and cannot be deleted.")


class AuditLogManager(models.Manager):
    """Manager enforcing append-only hash-chained creation of audit entries."""

    def get_queryset(self) -> AuditLogQuerySet:
        return AuditLogQuerySet(self.model, using=self._db)

    def acquire_chain_lock(self) -> None:
        """Acquire the transaction-scoped advisory lock before row locks to prevent deadlocks."""
        conn = connections[self.db]
        if conn.vendor == "postgresql":
            with conn.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [AUDIT_CHAIN_LOCK_KEY])

    def record(
        self,
        *,
        action: str,
        actor=None,
        document=None,
        document_id_snapshot=None,
        document_title_snapshot: str = "",
        target_user=None,
        metadata: dict | None = None,
        ip_address: str | None = None,
        user_agent: str = "",
    ) -> "AuditLog":
        """Create a hash-chained audit entry atomically inside a database transaction."""
        with transaction.atomic():
            self.acquire_chain_lock()
            latest = self.select_for_update().order_by("-id").first()
            previous_hash = latest.entry_hash if latest else GENESIS_HASH
            created_at = timezone.now()
            event_id = uuid.uuid4()

            actor_email = getattr(actor, "email", "") if actor else ""
            target_user_email = getattr(target_user, "email", "") if target_user else ""
            doc_id = document.id if document is not None else document_id_snapshot
            doc_title = document.title if document is not None else document_title_snapshot
            clean_metadata = metadata or {}
            clean_user_agent = (user_agent or "")[:512]

            entry_hash = self.model.compute_entry_hash(
                event_id=str(event_id),
                actor_id=str(actor.id) if actor else "",
                actor_email=actor_email,
                action=action,
                document_id=str(doc_id) if doc_id else "",
                document_title=doc_title,
                target_user_id=str(target_user.id) if target_user else "",
                target_user_email=target_user_email,
                metadata=clean_metadata,
                ip_address=ip_address or "",
                user_agent=clean_user_agent,
                created_at=created_at.isoformat(),
                previous_hash=previous_hash,
            )

            entry = self.model(
                event_id=event_id,
                actor=actor,
                actor_email=actor_email,
                action=action,
                document=document,
                document_id_snapshot=doc_id,
                document_title_snapshot=doc_title,
                target_user=target_user,
                target_user_email=target_user_email,
                metadata=clean_metadata,
                ip_address=ip_address,
                user_agent=clean_user_agent,
                previous_hash=previous_hash,
                entry_hash=entry_hash,
                created_at=created_at,
            )
            entry.save()
            return entry


class AuditLog(models.Model):
    """Append-only, SHA-256 hash-chained security audit trail."""

    class Action(models.TextChoices):
        USER_REGISTERED = "USER_REGISTERED", "User registered"
        USER_LOGIN = "USER_LOGIN", "User logged in"
        USER_LOGOUT = "USER_LOGOUT", "User logged out"
        LOGIN_FAILED = "LOGIN_FAILED", "Login failed"
        DOCUMENT_UPLOADED = "DOCUMENT_UPLOADED", "Document uploaded"
        DOCUMENT_VIEWED = "DOCUMENT_VIEWED", "Document viewed"
        DOCUMENT_DOWNLOADED = "DOCUMENT_DOWNLOADED", "Document downloaded"
        DOCUMENT_DELETED = "DOCUMENT_DELETED", "Document deleted"
        SHARE_GRANTED = "SHARE_GRANTED", "Share granted"
        SHARE_UPDATED = "SHARE_UPDATED", "Share permission updated"
        SHARE_REVOKED = "SHARE_REVOKED", "Share revoked"
        ACCESS_DENIED = "ACCESS_DENIED", "Access denied"
        DOCUMENT_SHARED = "DOCUMENT_SHARED", "Document shared"
        DOCUMENT_SHARE_REVOKED = "DOCUMENT_SHARE_REVOKED", "Document share revoked"
        DOCUMENT_SHARE_PERMISSION_CHANGED = (
            "DOCUMENT_SHARE_PERMISSION_CHANGED",
            "Document share permission changed",
        )
        SHARED_DOCUMENT_VIEWED = "SHARED_DOCUMENT_VIEWED", "Shared document viewed"
        SHARED_DOCUMENT_DOWNLOADED = "SHARED_DOCUMENT_DOWNLOADED", "Shared document downloaded"
        SHARE_ACCESS_DENIED = "SHARE_ACCESS_DENIED", "Share access denied"

    id = models.BigAutoField(primary_key=True)
    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    actor_email = models.EmailField(blank=True, default="")
    action = models.CharField(max_length=64, choices=Action.choices, db_index=True)
    document = models.ForeignKey(
        "documents.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    document_id_snapshot = models.UUIDField(null=True, blank=True, db_index=True)
    document_title_snapshot = models.CharField(max_length=255, blank=True, default="")
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="targeted_audit_events",
    )
    target_user_email = models.EmailField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True, default="")
    previous_hash = models.CharField(max_length=64, editable=False)
    entry_hash = models.CharField(max_length=64, unique=True, editable=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_index=True)

    objects = AuditLogManager()

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["document_id_snapshot", "-id"], name="audit_doc_snap_id_idx"),
            models.Index(fields=["actor", "-id"], name="audit_actor_id_idx"),
        ]

    @staticmethod
    def compute_entry_hash(
        *,
        event_id: str,
        actor_id: str,
        actor_email: str,
        action: str,
        document_id: str,
        document_title: str,
        target_user_id: str,
        target_user_email: str,
        metadata: dict,
        ip_address: str,
        user_agent: str,
        created_at: str,
        previous_hash: str,
    ) -> str:
        payload = {
            "event_id": event_id,
            "actor_id": actor_id,
            "actor_email": actor_email,
            "action": action,
            "document_id": document_id,
            "document_title": document_title,
            "target_user_id": target_user_id,
            "target_user_email": target_user_email,
            "metadata": metadata,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "created_at": created_at,
            "previous_hash": previous_hash,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def verify_entry_hash(self) -> bool:
        expected = self.compute_entry_hash(
            event_id=str(self.event_id),
            actor_id=str(self.actor_id) if self.actor_id else "",
            actor_email=self.actor_email,
            action=self.action,
            document_id=str(self.document_id_snapshot) if self.document_id_snapshot else "",
            document_title=self.document_title_snapshot,
            target_user_id=str(self.target_user_id) if self.target_user_id else "",
            target_user_email=self.target_user_email,
            metadata=self.metadata or {},
            ip_address=self.ip_address or "",
            user_agent=self.user_agent or "",
            created_at=self.created_at.isoformat(),
            previous_hash=self.previous_hash,
        )
        return self.entry_hash == expected

    @classmethod
    def verify_chain(cls) -> tuple[bool, int | None]:
        """Verify hash-chain continuity and integrity across all audit entries.

        Returns ``(True, None)`` if valid, or ``(False, offending_entry_id)``.
        """
        expected_prev = GENESIS_HASH
        for entry in cls.objects.order_by("id").iterator():
            if entry.previous_hash != expected_prev or not entry.verify_entry_hash():
                return False, entry.id
            expected_prev = entry.entry_hash
        return True, None

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("AuditLog records are append-only and cannot be modified.")
        if not self.entry_hash:
            raise ValueError("AuditLog entries must be created via AuditLog.objects.record().")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("AuditLog records are append-only and cannot be deleted.")

    def __str__(self) -> str:
        return f"[{self.id}] {self.action} by {self.actor_email or 'system'} ({self.created_at.isoformat()})"
