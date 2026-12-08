"""Serializers for safe document metadata exposure (never exposing storage internals)."""

from rest_framework import serializers

from .models import Document
from .validators import INLINE_SAFE_MIME_TYPES


class DocumentMetadataSerializer(serializers.ModelSerializer):
    """Exposes safe document metadata without storage paths, buckets, or credentials."""

    can_preview_inline = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()
    permission = serializers.SerializerMethodField()
    can_download = serializers.SerializerMethodField()
    active_share_count = serializers.SerializerMethodField()
    shared_by_email = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = (
            "id",
            "title",
            "original_filename",
            "mime_type",
            "file_size",
            "sha256_hash",
            "can_preview_inline",
            "is_owner",
            "permission",
            "can_download",
            "active_share_count",
            "shared_by_email",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def _access(self):
        return self.context.get("access")

    def _is_caller_owner(self, obj: Document) -> bool:
        access = self._access()
        if access is not None:
            return access.is_owner
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and obj.owner_id == user.id)

    def get_can_preview_inline(self, obj: Document) -> bool:
        return obj.mime_type in INLINE_SAFE_MIME_TYPES

    def get_is_owner(self, obj: Document) -> bool:
        return self._is_caller_owner(obj)

    def get_permission(self, obj: Document) -> str:
        access = self._access()
        if access is not None:
            return "OWNER" if access.is_owner else access.share.permission
        return "OWNER" if self._is_caller_owner(obj) else "NONE"

    def get_can_download(self, obj: Document) -> bool:
        access = self._access()
        if access is not None:
            return access.can_download
        return self._is_caller_owner(obj)

    def get_active_share_count(self, obj: Document) -> int | None:
        if not self._is_caller_owner(obj):
            return None
        annotated = getattr(obj, "active_share_count", None)
        if annotated is not None:
            return annotated
        return obj.shares.filter(is_active=True).count()

    def get_shared_by_email(self, obj: Document) -> str | None:
        access = self._access()
        if access is not None and not access.is_owner and access.share is not None:
            return access.share.granted_by.email
        return None
