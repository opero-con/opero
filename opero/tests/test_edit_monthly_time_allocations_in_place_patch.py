import json

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4 import edit_monthly_time_allocations_in_place as patch

DOCTYPE = "Monthly Time Allocation"


class TestEditMonthlyTimeAllocationsInPlacePatch(FrappeTestCase):
	def setUp(self):
		frappe.db.delete(DOCTYPE)
		self.manager = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"pm-{frappe.generate_hash(length=8)}@example.com",
				"first_name": "PM",
			}
		).insert(ignore_permissions=True)
		pm_employee = self._record("Employee", first_name="PM", employee_name="PM", user_id=self.manager.name)
		self.project = self._record(
			"Project",
			project_name="Patch test " + frappe.generate_hash(length=8),
			custom_project_manager=pm_employee,
		)
		self.task = self._record("Task", subject="Patch test", project=self.project)
		self.employee = self._record("Employee", first_name="Planned", employee_name="Planned")

	def _record(self, doctype, **values):
		doc = frappe.get_doc(
			dict(doctype=doctype, name="patch-test-" + frappe.generate_hash(length=10), **values)
		)
		doc.db_insert()
		return doc.name

	def _allocation(self, month_start, hours, docstatus, deliverables=None, creation=None):
		return self._record(
			DOCTYPE,
			task=self.task,
			project=self.project,
			employee=self.employee,
			personnel_name="Planned",
			month=frappe.utils.getdate(month_start).strftime("%b"),
			year=month_start[:4],
			month_start=month_start,
			hours=hours,
			deliverables=deliverables,
			docstatus=docstatus,
			creation=creation or frappe.utils.now(),
		)

	def _rows(self):
		return frappe.get_all(
			DOCTYPE,
			fields=["name", "month_start", "hours", "deliverables", "docstatus"],
			order_by="month_start",
		)

	def test_merges_months_and_reviews_leftover_drafts(self):
		keep = self._allocation("2026-01-01", 4, 1, "Plan", creation="2026-01-01 10:00:00")
		extra = self._allocation("2026-01-01", 3, 1, "Report", creation="2026-01-02 10:00:00")
		self._allocation("2026-01-01", 9, 0)
		self._allocation("2026-01-01", 5, 2)
		self._allocation("2026-02-01", 6, 0, "Survey")

		patch.execute()

		rows = self._rows()
		self.assertEqual(
			[(row.name, str(row.month_start), row.hours, row.deliverables, row.docstatus) for row in rows],
			[(keep, "2026-01-01", 7, "Plan\n\nReport", 0)],
		)
		self.assertTrue(
			frappe.db.exists(
				"Comment", {"reference_name": keep, "content": f"Merged {extra} into this allocation."}
			)
		)
		todo = frappe.get_all(
			"ToDo",
			{"reference_type": "Task", "reference_name": self.task},
			["allocated_to", "description"],
		)
		self.assertEqual(len(todo), 1)
		self.assertEqual(todo[0].allocated_to, self.manager.name)
		self.assertIn("Planned, Feb 2026, 6h. Deliverables: Survey", todo[0].description)

	def test_reports_read_every_allocation_but_not_other_tables(self):
		query = (
			"SELECT a.hours FROM `tabMonthly Time Allocation` a WHERE a.docstatus = 1 "
			"UNION SELECT a.name FROM `tabAttendance` a WHERE a.docstatus = 1 "
			"UNION SELECT hours FROM `tabMonthly Time Allocation` WHERE docstatus = 1"
		)
		self.assertEqual(
			patch.include_unsubmitted_allocations(query),
			"SELECT a.hours FROM `tabMonthly Time Allocation` a WHERE a.docstatus < 2 "
			"UNION SELECT a.name FROM `tabAttendance` a WHERE a.docstatus = 1 "
			"UNION SELECT hours FROM `tabMonthly Time Allocation` WHERE docstatus < 2",
		)

	def test_report_builder_settings_drop_the_submitted_filter(self):
		name = f"Patch test {frappe.generate_hash(length=8)}"
		settings = {"filters": [[DOCTYPE, "docstatus", "=", "1"], [DOCTYPE, "hours", ">", "0"]]}
		frappe.get_doc(
			{
				"doctype": "Report",
				"report_name": name,
				"ref_doctype": DOCTYPE,
				"report_type": "Report Builder",
				"is_standard": "No",
				"module": "Opero",
				"json": json.dumps(settings),
			}
		).insert(ignore_permissions=True)
		patch.read_all_allocations_in_reports()
		filters = json.loads(frappe.db.get_value("Report", name, "json"))["filters"]
		self.assertEqual(filters, [[DOCTYPE, "hours", ">", "0"]])
