"""Task form shows the hours totals in the standard Actual section."""

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4.group_task_hours_in_actual_section import ACTUAL_SECTION, LABELS, REMOVED


class TestTaskFormLayout(FrappeTestCase):
	def test_time_budget_flows_into_actual_section(self):
		fieldnames = [field.fieldname for field in frappe.get_meta("Task").fields]
		start = fieldnames.index("custom_budget") + 1
		self.assertEqual(fieldnames[start : start + len(ACTUAL_SECTION)], ACTUAL_SECTION)

	def test_logged_hours_open_and_total_allocated_closes_the_section(self):
		fields = frappe.get_meta("Task").fields
		fieldnames = [field.fieldname for field in fields]
		start, end = fieldnames.index("sb_actual"), fieldnames.index("sb_details")
		inputs = [field.fieldname for field in fields[start:end] if not field.fieldtype.endswith("Break")]
		self.assertEqual((inputs[0], inputs[-1]), ("actual_time", "custom_total_allocated"))

	def test_extra_section_and_columns_are_gone(self):
		fieldnames = {field.fieldname for field in frappe.get_meta("Task").fields}
		self.assertFalse(fieldnames & set(REMOVED))

	def test_log_labels_fit_on_one_line(self):
		meta = frappe.get_meta("Task")
		self.assertEqual({fieldname: meta.get_label(fieldname) for fieldname in LABELS}, LABELS)
