"""Task form keeps the Time Budget table above the hours totals in the standard Actual section."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4 import keep_task_allocation_grid_in_time_budget as grid_patch
from opero.patches.v0_4.group_task_hours_in_actual_section import ACTUAL_SECTION, LABELS, REMOVED
from opero.patches.v0_4.show_task_total_budget import DEAD_COLUMNS, FIELD, OLD, USED_LABEL


class TestTaskFormLayout(FrappeTestCase):
	def test_time_budget_flows_into_actual_section(self):
		fieldnames = [field.fieldname for field in frappe.get_meta("Task").fields]
		start = fieldnames.index("custom_budget") + 1
		section = [FIELD if fieldname == OLD else fieldname for fieldname in ACTUAL_SECTION]
		self.assertEqual(fieldnames[start : start + len(section)], section)

	def test_logged_hours_open_and_total_budget_closes_the_section(self):
		fields = frappe.get_meta("Task").fields
		fieldnames = [field.fieldname for field in fields]
		start, end = fieldnames.index("sb_actual"), fieldnames.index("sb_details")
		inputs = [field.fieldname for field in fields[start:end] if not field.fieldtype.endswith("Break")]
		self.assertEqual((inputs[0], inputs[-1]), ("actual_time", "expected_time"))

	def test_old_total_columns_are_dropped(self):
		self.assertFalse([column for column in DEAD_COLUMNS if frappe.db.has_column("Task", column)])

	def test_extra_section_and_columns_are_gone(self):
		fieldnames = {field.fieldname for field in frappe.get_meta("Task").fields}
		self.assertFalse(fieldnames & set(REMOVED))

	def test_log_labels_fit_on_one_line(self):
		meta = frappe.get_meta("Task")
		labels = {**LABELS, "actual_time": USED_LABEL}
		self.assertEqual({fieldname: meta.get_label(fieldname) for fieldname in labels}, labels)

	def test_allocation_grid_stays_in_the_time_budget_section(self):
		fieldnames = [field.fieldname for field in frappe.get_meta("Task").fields]
		start, end = fieldnames.index("custom_section_break_tktk3"), fieldnames.index("sb_actual")
		self.assertIn("custom_allocation_grid", fieldnames[start:end])

	def test_grid_left_after_the_actual_section_moves_back(self):
		original = frappe.db.get_value("Property Setter", grid_patch.FIELD_ORDER, "value")
		self.addCleanup(self._restore_field_order, original)
		order = [field for field in json.loads(original) if field != "custom_allocation_grid"]
		order.insert(order.index("expected_time") + 1, "custom_allocation_grid")
		frappe.db.set_value("Property Setter", grid_patch.FIELD_ORDER, "value", json.dumps(order))
		frappe.clear_cache(doctype="Task")
		grid_patch.execute()
		fieldnames = [field.fieldname for field in frappe.get_meta("Task").fields]
		start = fieldnames.index("custom_section_break_tktk3")
		self.assertEqual(fieldnames[start : start + 4], [*grid_patch.TIME_BUDGET, "sb_actual"])

	def _restore_field_order(self, value):
		frappe.db.set_value("Property Setter", grid_patch.FIELD_ORDER, "value", value)
		frappe.clear_cache(doctype="Task")
