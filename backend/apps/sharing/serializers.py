"""Serializers for document sharing and recipient access listings."""

from rest_framework import serializers

from apps.documents.validators import INLINE_SAFE_MIME_TYPES

from .models import DocumentShare


class DocumentShareSerializer(serializers.ModelSerializer):
    """Owner-facing representation of an active or revoked document share."""

    document_id = serializers.UUIDField(source="document.id", read_only=True)
    recipient_email = serializers.EmailField(source="shared_with.email", read_only=True)
    recipient_name = serializers.CharField(source="shared_with.full_name", read_only=True)

    class Meta:
        model = DocumentShare
        fields = (
            "id",
            "document_id",
            "recipient_email",
            "recipient_name",
            "permission",
            "is_active",
            "created_at",
            "updated_at",
            "revoked_at",
        )
        read_only_fields = fields


class CreateShareSerializer(serializers.Serializer):
    """Validates share creation requests by recipient email and permission."""

    recipient_email = serializers.EmailField(required=True)
    permission = serializers.ChoiceField(
        choices=DocumentShare.Permission.choices,
        default=DocumentShare.Permission.VIEW,
    )

    def validate_recipient_email(self, value: str) -> str:
        return value.strip().lower()


class UpdateSharePermissionSerializer(serializers.Serializer):
    """Validates permission updates for an active document share."""

    permission = serializers.ChoiceField(
        choices=DocumentShare.Permission.choices,
        required=True,
    )


class SharedWithMeItemSerializer(serializers.ModelSerializer):
    """Recipient-facing summary of a document actively shared with the user."""

    share_id = serializers.UUIDField(source="id", read_only=True)
    id = serializers.UUIDField(source="document.id", read_only=True)
    title = serializers.CharField(source="document.title", read_only=True)
    original_filename = serializers.CharField(source="document.original_filename", read_only=True)
    mime_type = serializers.CharField(source="document.mime_type", read_only=True)
    file_size = serializers.IntegerField(source="document.file_size", read_only=True)
    sha256_hash = serializers.CharField(source="document.sha256_hash", read_only=True)
    can_preview_inline = serializers.SerializerMethodField()
    can_download = serializers.SerializerMethodField()
    shared_by_email = serializers.EmailField(source="granted_by.email", read_only=True)
    shared_by_name = serializers.CharField(source="granted_by.full_name", read_only=True)
    shared_at = serializers.DateTimeField(source="created_at", read_only=True)
    created_at = serializers.DateTimeField(source="document.created_at", read_only=True)
    updated_at = serializers.DateTimeField(source="document.updated_at", read_only=True)

    class Meta:
        model = DocumentShare
        fields = (
            "share_id",
            "id",
            "title",
            "original_filename",
            "mime_type",
            "file_size",
            "sha256_hash",
            "can_preview_inline",
            "permission",
            "can_download",
            "shared_by_email",
            "shared_by_name",
            "shared_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_can_preview_inline(self, obj: DocumentShare) -> bool:
        return obj.document.mime_type in INLINE_SAFE_MIME_TYPES

    def get_can_download(self, obj: DocumentShare) -> bool:
        return obj.permission == DocumentShare.Permission.DOWNLOAD
