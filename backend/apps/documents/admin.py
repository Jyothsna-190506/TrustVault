from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "mime_type", "file_size", "created_at")
    search_fields = ("title", "original_filename", "owner__email")
    readonly_fields = ("id", "sha256_hash", "storage_bucket", "storage_path", "created_at", "updated_at")
