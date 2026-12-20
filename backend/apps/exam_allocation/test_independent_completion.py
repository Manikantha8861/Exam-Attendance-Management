"""Stage 5 regression cases for later isolated verification; not executed."""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.test import SimpleTestCase
from ninja.errors import HttpError

from apps.exam_allocation import allocation_changes, assignment_changes
from apps.exam_allocation.audit import denied_change


class AssignmentAuthorizationCases(SimpleTestCase):
    def test_replacement_missing_reason_is_rejected(self):
        with self.assertRaises(HttpError):
            assignment_changes.replace(None, uuid4(), uuid4(), 1, "", uuid4())

    def test_revocation_missing_reason_is_rejected(self):
        with self.assertRaises(HttpError):
            assignment_changes.revoke(None, uuid4(), 1, "", uuid4())

    def test_replacement_checks_supervisor_permission(self):
        with patch("apps.exam_allocation.assignment_changes.transaction.atomic", return_value=nullcontext()), \
             patch("apps.exam_allocation.assignment_changes.authorize", side_effect=HttpError(403, "Denied")):
            with self.assertRaises(HttpError):
                assignment_changes.replace(None, uuid4(), uuid4(), 1, "valid reason", uuid4())

    def test_revocation_checks_supervisor_permission(self):
        with patch("apps.exam_allocation.assignment_changes.transaction.atomic", return_value=nullcontext()), \
             patch("apps.exam_allocation.assignment_changes.authorize", side_effect=HttpError(403, "Denied")):
            with self.assertRaises(HttpError):
                assignment_changes.revoke(None, uuid4(), 1, "valid reason", uuid4())


class AllocationStateCases(SimpleTestCase):
    def test_missing_evidence_is_denied(self):
        with patch("apps.exam_allocation.allocation_changes.transaction.atomic", return_value=nullcontext()):
            with self.assertRaises(HttpError):
                allocation_changes.change(None, uuid4(), version=1, reason="valid reason", evidence="", key=uuid4())

    def test_authorization_is_required(self):
        with patch("apps.exam_allocation.allocation_changes.transaction.atomic", return_value=nullcontext()), \
             patch("apps.exam_allocation.allocation_changes.authorize", side_effect=HttpError(403, "Denied")):
            with self.assertRaises(HttpError):
                allocation_changes.change(None, uuid4(), version=1, reason="valid reason",
                    evidence="evidence reference", key=uuid4())

    def test_retry_key_for_different_actor_is_rejected(self):
        member = SimpleNamespace(tenant_id="tenant")
        request = SimpleNamespace(user=SimpleNamespace(pk=1))
        prior = SimpleNamespace(actor_id=2, digest="not-matching")
        with patch("apps.exam_allocation.allocation_changes.authorize", return_value=member), \
             patch("apps.exam_allocation.allocation_changes.Confirmation") as confirmation:
            confirmation.objects.filter.return_value.first.return_value = prior
            with self.assertRaises(HttpError):
                allocation_changes._prepare(request, uuid4(), 1, "valid reason", "evidence reference",
                    uuid4(), {"operation": "cancel"})


class AuditWrapperCases(SimpleTestCase):
    def test_denial_audited_without_untrusted_target_or_reason(self):
        request = SimpleNamespace(user=SimpleNamespace(is_authenticated=False), session={})
        @denied_change("test.denied", "Allocation")
        def operation(request, **kwargs):
            raise HttpError(403, "Denied")
        with patch("apps.exam_allocation.audit.transaction.atomic", return_value=nullcontext()), \
             patch("apps.exam_allocation.audit.record_event") as record:
            with self.assertRaises(HttpError):
                operation(request, allocation_id=uuid4(), payload=SimpleNamespace(reason="sensitive"))
        self.assertEqual(record.call_args.kwargs["target_id"], "")
        self.assertEqual(record.call_args.kwargs["reason"], "")
        self.assertEqual(record.call_args.kwargs["outcome"], "denied")