from django.contrib import admin

from .models import DocumentShare


@admin.register(DocumentShare)
class DocumentShareAdmin(admin.ModelAdmin):
    list_display = ("document", "shared_with", "permission", "is_active", "granted_by", "created_at", "revoked_at")
    list_filter = ("permission", "is_active")
    search_fields = ("document__title", "shared_with__email", "granted_by__email")
    readonly_fields = ("id", "created_at", "updated_at")
