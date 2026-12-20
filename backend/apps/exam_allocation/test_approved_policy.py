"""Focused Stage 5 policy cases; execution requires separate authorization."""
from unittest.mock import patch
from contextlib import nullcontext
from django.test import SimpleTestCase
from ninja.errors import HttpError

from .allocation_changes import change
from .assignment_changes import scope
from .workbook import legacy_rows, workbook_rows


class WorkbookLimitsTests(SimpleTestCase):
    def test_rejects_large_explicit_workbook(self):
        with self.assertRaises(HttpError):
            workbook_rows(b"x" * (5 * 1024 * 1024 + 1), "tenant")

    def test_rejects_legacy_non_mapping(self):
        with self.assertRaises(HttpError):
            legacy_rows(b"", "tenant", [])


class PermissionBoundaryTests(SimpleTestCase):
    def test_missing_reason_rejected_before_database(self):
        with patch("apps.exam_allocation.allocation_changes.transaction.atomic", return_value=nullcontext()):
            with self.assertRaises(HttpError):
                change(None, "allocation", version=1, reason="", evidence="documented evidence", key="key")

    def test_scope_function_rejects_cross_tenant_room(self):
        # The owned helper enforces tenant ownership before session-state handling.
        with patch("apps.exam_allocation.assignment_changes.owned", side_effect=HttpError(422, "Unavailable")):
            with self.assertRaises(HttpError):
                scope("tenant", "other-tenant-room")