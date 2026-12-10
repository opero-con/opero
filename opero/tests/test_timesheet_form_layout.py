"""Timesheet form follows the order people fill it in and knows the standard day."""

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.api.timesheet import get_other_hours_on_date


class TestTimesheetFormLayout(FrappeTestCase):
	def test_notes_follow_time_logs_and_total_on_the_same_tab(self):
		fields = frappe.get_meta("Timesheet").fields
		fieldnames = [field.fieldname for field in fields]
		start, end = fieldnames.index("time_logs"), fieldnames.index("note")
		self.assertLess(start, fieldnames.index("total_hours"))
		self.assertLess(fieldnames.index("total_hours"), end)
		self.assertNotIn("Tab Break", [field.fieldtype for field in fields[start:end]])

	def test_hours_help_is_short(self):
		self.assertEqual(
			frappe.get_meta("Timesheet").get_field("time_logs").label, "Hours as decimals: 1.5 = 1 h 30 min"
		)

	def test_total_hours_label(self):
		self.assertEqual(frappe.get_meta("Timesheet").get_field("total_hours").label, "Total")

	def test_other_hours_on_date_counts_other_live_sheets_that_day(self):
		employee = frappe.get_doc({"doctype": "Employee", "first_name": "Day Total", "name": "EMP-DAY-TOTAL"})
		employee.db_insert()
		for name, docstatus, from_time, hours in [
			("TS-DAY-THIS", 0, "2026-12-03 09:00:00", 5),
			("TS-DAY-DRAFT", 0, "2026-12-03 14:00:00", 1.5),
			("TS-DAY-SUBMITTED", 1, "2026-12-03 15:30:00", 0.5),
			("TS-DAY-CANCELLED", 2, "2026-12-03 16:00:00", 3),
			("TS-DAY-NEXT", 0, "2026-12-04 09:00:00", 8),
		]:
			timesheet = frappe.get_doc(
				{"doctype": "Timesheet", "name": name, "employee": employee.name, "docstatus": docstatus}
			)
			timesheet.db_insert()
			row = frappe.get_doc(
				{
					"doctype": "Timesheet Detail",
					"parent": name,
					"parenttype": "Timesheet",
					"parentfield": "time_logs",
					"from_time": from_time,
					"hours": hours,
				}
			)
			row.db_insert()

		self.assertEqual(get_other_hours_on_date(employee.name, "2026-12-03", "TS-DAY-THIS"), 2)
