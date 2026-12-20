"""Stage 5 policy cases authored for later isolated execution."""
import io
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from ninja.errors import HttpError
from openpyxl import Workbook

from . import allocation_changes, assignment_changes, workbook


class AssignmentStateTests(SimpleTestCase):
    def setUp(self):
        self.member = SimpleNamespace(tenant_id="t")
        self.actor = SimpleNamespace(user=SimpleNamespace(pk=1))
        self.room = SimpleNamespace(exam_id="exam", room_id="room")
        invigilator = SimpleNamespace(tenant_id="t", membership=SimpleNamespace(tenant_id="t"))
        self.assignment = SimpleNamespace(id="a", version=1, active=True,
                                          exam_room_id="r", invigilator=invigilator)
        self.atomic = patch("apps.exam_allocation.assignment_changes.transaction.atomic", return_value=nullcontext())
        self.auth = patch("apps.exam_allocation.assignment_changes.authorize", return_value=self.member)
        self.retry = patch("apps.exam_allocation.assignment_changes.retry", return_value=("digest", None))
        for item in (self.atomic, self.auth, self.retry):
            item.start()
            self.addCleanup(item.stop)

    def call_revoke(self, status):
        with patch("apps.exam_allocation.assignment_changes.Assignment") as model:
            model.objects.select_for_update.return_value.filter.return_value.first.return_value = self.assignment
            with patch("apps.exam_allocation.assignment_changes.scope",
                       return_value=(self.room, SimpleNamespace(status=status))):
                with self.assertRaises(HttpError):
                    assignment_changes.revoke(self.actor, "a", 1, "valid reason", "key", "grant")

    def test_open_session_stays_blocked_even_with_grant(self):
        self.call_revoke("open")

    def test_closed_session_rejects_assignment_change(self):
        self.call_revoke("closed")

    def test_stale_assignment_rejected(self):
        self.assignment.version = 2
        with patch("apps.exam_allocation.assignment_changes.Assignment") as model:
            model.objects.select_for_update.return_value.filter.return_value.first.return_value = self.assignment
            with self.assertRaises(HttpError):
                assignment_changes.revoke(self.actor, "a", 1, "valid reason", "key")


class AllocationEvidenceTests(SimpleTestCase):
    def test_missing_evidence_is_rejected_before_access(self):
        with patch("apps.exam_allocation.allocation_changes.transaction.atomic", return_value=nullcontext()):
            with self.assertRaises(HttpError):
                allocation_changes.change(None, "id", version=1, reason="valid reason", evidence="", key="key")


class LegacyAliasesTests(SimpleTestCase):
    def make_workbook(self, extra_headers):
        wb = Workbook()
        ws = wb.active
        ws.title = "Exam Student Allocation"
        ws.append(["USN", "Subject Code", "Room", "Bench", "Seat", *extra_headers])
        ws.append(["T1", "S1", "R1", "B1", "Left", *(["09:30"] * len(extra_headers))])
        stream = io.BytesIO()
        wb.save(stream)
        return stream.getvalue()

    def test_every_date_time_session_alias_is_rejected(self):
        aliases = ["date", "examinationdate", "examdateandtime", "starttime", "examstarttime",
                   "examinationstarttime", "endtime", "examendtime", "examsession", "slot", "batch"]
        for alias in aliases:
            with self.subTest(alias=alias):
                rows, errors = workbook.legacy_rows(self.make_workbook([alias]), "t", {})
                self.assertFalse(rows)
                self.assertIn("mapping", errors[0]["message"].lower())

    def test_duplicate_headers_cannot_hide_unsupported_value(self):
        rows, errors = workbook.legacy_rows(self.make_workbook(["starttime", "starttime"]), "t", {})
        self.assertFalse(rows)
        self.assertTrue(errors)