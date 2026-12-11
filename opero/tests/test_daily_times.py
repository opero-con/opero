"""Daily retrospective scheduling regressions; no database writes."""

from datetime import datetime
from unittest import TestCase
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.events.timesheet import generate_daily_times


class TestDailyTimes(TestCase):
	def setUp(self):
		self.doc = MagicMock()
		self.doc.docstatus = 0
		self.doc.employee = "EMP-1"
		self.doc.name = "TS-1"
		self.doc.get_doc_before_save.return_value = None
		self.doc.time_logs = [frappe._dict(idx=1, from_time="2026-09-30 21:54:32", hours=2.5)]
		self.frappe_patch = patch("opero.events.timesheet.frappe")
		self.frappe = self.frappe_patch.start()
		self.addCleanup(self.frappe_patch.stop)
		self.db = self.frappe.db
		self.limit = 7
		self.start_time = "08:00:00"
		self.frappe.get_cached_doc.side_effect = lambda doctype: frappe._dict(
			standard_working_hours=self.limit, custom_work_day_starts_at=self.start_time
		)
		self.db.sql.return_value = []

		def throw(message, **kwargs):
			raise ValueError(message)

		self.frappe.throw.side_effect = throw

	def test_late_entry_stays_on_selected_day(self):
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[0].from_time, datetime(2026, 9, 30, 8))
		self.assertEqual(self.doc.time_logs[0].to_time, datetime(2026, 9, 30, 10, 30))

	def test_skips_occupied_intervals_and_preserves_other_records(self):
		self.db.sql.return_value = [
			frappe._dict(from_time="2026-09-30 09:00:00", to_time="2026-09-30 11:00:00", hours=2)
		]
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[0].from_time, datetime(2026, 9, 30, 11))
		self.assertEqual(self.doc.time_logs[0].to_time, datetime(2026, 9, 30, 13, 30))

	def test_daily_total_can_exceed_standard_hours_across_timesheets(self):
		self.db.sql.return_value = [
			frappe._dict(from_time="2026-09-30 08:00:00", to_time="2026-09-30 14:00:00", hours=6)
		]
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[0].from_time, datetime(2026, 9, 30, 14))
		self.assertEqual(self.doc.time_logs[0].to_time, datetime(2026, 9, 30, 16, 30))

	def test_multiple_rows_can_exceed_standard_working_hours(self):
		self.doc.time_logs.append(frappe._dict(idx=2, from_time="2026-09-30 22:00:00", hours=7))
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[1].from_time, datetime(2026, 9, 30, 10, 30))
		self.assertEqual(self.doc.time_logs[1].to_time, datetime(2026, 9, 30, 17, 30))

	def test_nine_and_a_half_hours_can_be_submitted(self):
		self.doc.docstatus = 1
		self.doc.get_doc_before_save.return_value = frappe._dict(docstatus=0)
		self.doc.time_logs[0].hours = 9.5
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[0].to_time, datetime(2026, 9, 30, 17, 30))

	def test_does_not_spill_when_day_is_full(self):
		self.db.sql.return_value = [
			frappe._dict(from_time="2026-09-30 09:00:00", to_time="2026-09-30 23:00:00", hours=14)
		]
		with self.assertRaisesRegex(ValueError, "cannot fit"):
			generate_daily_times(self.doc)

	def test_mixed_dates_blocked(self):
		self.doc.time_logs.append(frappe._dict(idx=2, from_time="2026-10-01 00:00:00", hours=0.5))
		with self.assertRaisesRegex(ValueError, "same work date"):
			generate_daily_times(self.doc)

	def test_standard_working_hours_is_not_required(self):
		for value in (None, 0, -1, float("nan")):
			with self.subTest(standard_hours=value):
				self.limit = value
				generate_daily_times(self.doc)
				self.assertEqual(self.doc.time_logs[0].from_time, datetime(2026, 9, 30, 8))

	def test_approved_record_unchanged(self):
		self.doc.get_doc_before_save.return_value = frappe._dict(docstatus=1)
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[0].from_time, "2026-09-30 21:54:32")
		self.db.sql.assert_not_called()

	def test_approval_runs_generator(self):
		self.doc.docstatus = 1
		self.doc.get_doc_before_save.return_value = frappe._dict(docstatus=0)
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[0].from_time, datetime(2026, 9, 30, 8))

	def test_rows_are_scheduled_consecutively(self):
		self.doc.time_logs.append(frappe._dict(idx=2, from_time="2026-09-30 23:00:00", hours=1))
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[1].from_time, datetime(2026, 9, 30, 10, 30))
		self.assertEqual(self.doc.time_logs[1].to_time, datetime(2026, 9, 30, 11, 30))

	def test_missing_personnel_blocks(self):
		self.doc.employee = None
		with self.assertRaisesRegex(ValueError, "Personnel"):
			generate_daily_times(self.doc)

	def test_zero_hours_blocks(self):
		self.doc.time_logs[0].hours = 0
		with self.assertRaisesRegex(ValueError, "greater than zero"):
			generate_daily_times(self.doc)

	def test_cancelled_document_is_not_rescheduled(self):
		self.doc.docstatus = 2
		generate_daily_times(self.doc)
		self.db.sql.assert_not_called()

	def test_exact_midnight_is_allowed(self):
		self.doc.time_logs[0].hours = 16
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs[0].to_time, datetime(2026, 10, 1))

	def test_seven_hours_stay_in_one_row_at_configured_start(self):
		self.start_time = "08:30:00"
		self.limit = 7
		row = self.doc.time_logs[0]
		row.update(hours=7, task="TASK-1", billing_hours=7)
		generate_daily_times(self.doc)
		generate_daily_times(self.doc)
		self.assertEqual(self.doc.time_logs, [row])
		self.assertEqual(row.from_time, datetime(2026, 9, 30, 8, 30))
		self.assertEqual(row.to_time, datetime(2026, 9, 30, 15, 30))
		self.assertEqual((row.hours, row.billing_hours, row.task), (7, 7, "TASK-1"))
		self.doc.append.assert_not_called()

	def test_missing_day_start_uses_eight_thirty(self):
		for value in (None, ""):
			with self.subTest(start=value):
				self.start_time = value
				generate_daily_times(self.doc)
				self.assertEqual(self.doc.time_logs[0].from_time, datetime(2026, 9, 30, 8, 30))


class TestDailyTimesStartSetting(FrappeTestCase):
	"""Reads the real HR Settings, where an empty Time field is not None."""

	def setUp(self):
		# The raw stored value: get_single_value would turn an empty setting into midnight.
		stored = frappe.db.sql(
			"select `value` from `tabSingles`"
			" where `doctype` = 'HR Settings' and `field` = 'custom_work_day_starts_at'"
		)
		self.addCleanup(self._restore_day_start, stored[0][0] if stored else None)

	def _restore_day_start(self, stored):
		frappe.db.set_single_value("HR Settings", "custom_work_day_starts_at", stored)
		frappe.clear_cache(doctype="HR Settings")

	def test_empty_day_start_uses_eight_thirty_not_midnight(self):
		frappe.db.sql(
			"update `tabSingles` set `value` = NULL"
			" where `doctype` = 'HR Settings' and `field` = 'custom_work_day_starts_at'"
		)
		frappe.clear_cache(doctype="HR Settings")
		doc = MagicMock(
			docstatus=0, employee="EMP-1", time_logs=[frappe._dict(idx=1, from_time="2026-12-04", hours=5)]
		)
		doc.name = "TS-START"
		doc.get_doc_before_save.return_value = None
		generate_daily_times(doc)
		self.assertEqual(str(doc.time_logs[0].from_time), "2026-12-04 08:30:00")
		self.assertEqual(str(doc.time_logs[0].to_time), "2026-12-04 13:30:00")

	def test_patch_fills_only_an_empty_day_start(self):
		from opero.patches.v0_4 import fill_empty_timesheet_start

		for stored, expected in ((None, "08:30:00"), ("09:15:00", "09:15:00"), ("00:00:00", "00:00:00")):
			with self.subTest(stored=stored):
				frappe.db.set_single_value("HR Settings", "custom_work_day_starts_at", stored)
				frappe.clear_cache(doctype="HR Settings")
				fill_empty_timesheet_start.execute()
				self.assertEqual(str(frappe.get_single("HR Settings").custom_work_day_starts_at), expected)
