"""Tests for append-only and hash-chained AuditLog guarantees."""

from django.core.exceptions import PermissionDenied
from django.test import TestCase

from apps.audit.models import GENESIS_HASH, AuditLog


class AuditLogImmutabilityTests(TestCase):
    """Ensure AuditLog entries cannot be modified or deleted via the ORM."""

    def test_audit_log_is_append_only_and_hash_chained(self):
        first = AuditLog.objects.record(
            action=AuditLog.Action.USER_REGISTERED,
            metadata={"source": "test-1"},
        )
        second = AuditLog.objects.record(
            action=AuditLog.Action.USER_LOGIN,
            metadata={"source": "test-2"},
        )

        self.assertEqual(first.previous_hash, GENESIS_HASH)
        self.assertEqual(second.previous_hash, first.entry_hash)
        self.assertTrue(first.verify_entry_hash())
        self.assertTrue(second.verify_entry_hash())

        with self.assertRaises(PermissionDenied):
            first.action = AuditLog.Action.USER_LOGOUT
            first.save()

        with self.assertRaises(PermissionDenied):
            first.delete()

        with self.assertRaises(PermissionDenied):
            AuditLog.objects.filter(pk=first.pk).update(actor_email="tampered@example.com")

        with self.assertRaises(PermissionDenied):
            AuditLog.objects.filter(pk=first.pk).delete()
