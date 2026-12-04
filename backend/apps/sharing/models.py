import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class DocumentShare(models.Model):
    """Access grant linking a Document to a specific registered recipient user."""

    class Permission(models.TextChoices):
        VIEW = "VIEW", "View only"
        DOWNLOAD = "DOWNLOAD", "View and download"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        "documents.Document",
        on_delete=models.CASCADE,
        related_name="shares",
    )
    shared_with = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_shares",
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="granted_shares",
    )
    permission = models.CharField(
        max_length=16,
        choices=Permission.choices,
        default=Permission.VIEW,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revoked_shares",
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "shared_with"],
                condition=Q(is_active=True),
                name="unique_active_share_per_user_document",
            ),
            models.CheckConstraint(
                condition=~Q(shared_with=F("granted_by")),
                name="prevent_self_share",
            ),
        ]
        indexes = [
            models.Index(fields=["shared_with", "is_active"], name="share_recipient_active_idx"),
            models.Index(fields=["document", "is_active"], name="share_doc_active_idx"),
        ]

    def __str__(self) -> str:
        state = "active" if self.is_active else "revoked"
        return f"{self.document_id} -> {self.shared_with_id} [{self.permission}, {state}]"
