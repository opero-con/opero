import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4 import rename_task_time_allocation_to_task_time_budget


class TestTimeBudgetRenames(FrappeTestCase):
	def test_task_budget_rows_are_task_time_budget(self):
		rename_task_time_allocation_to_task_time_budget.execute()
		self.assertFalse(frappe.db.exists("DocType", "Task Time Allocation"))
		self.assertEqual(frappe.get_meta("Task").get_field("custom_budget").options, "Task Time Budget")
