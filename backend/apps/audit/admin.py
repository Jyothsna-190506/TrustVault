from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "action", "actor_email", "document_title_snapshot", "target_user_email", "created_at")
    list_filter = ("action", "created_at")
    search_fields = ("actor_email", "document_title_snapshot", "target_user_email", "entry_hash")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
