import json

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_2.import_fc_site_config import DATA_DIR
from opero.patches.v0_4 import (
	point_allocation_reports_at_task_allocation,
	rename_consultant_task_to_consultant_task_order,
	rename_task_allocation_to_monthly_time_allocation,
	rename_task_time_allocation_to_task_time_budget,
)


class TestTimeBudgetRenames(FrappeTestCase):
	def test_task_budget_rows_are_task_time_budget(self):
		rename_task_time_allocation_to_task_time_budget.execute()
		self.assertFalse(frappe.db.exists("DocType", "Task Time Allocation"))
		self.assertEqual(frappe.get_meta("Task").get_field("custom_budget").options, "Task Time Budget")

	def test_monthly_allocations_are_monthly_time_allocation(self):
		report = frappe.get_doc(
			doctype="Report",
			report_name="Test Renamed Allocation Report",
			ref_doctype="Monthly Time Allocation",
			report_type="Query Report",
			is_standard="No",
			query="SELECT name FROM `tabMonthly Time Allocation`",
		).insert(ignore_permissions=True)
		frappe.db.set_value("Report", report.name, "query", "SELECT name FROM `tabTask Allocation`")

		rename_task_allocation_to_monthly_time_allocation.execute()

		self.assertFalse(frappe.db.exists("DocType", "Task Allocation"))
		self.assertEqual(
			frappe.db.get_value("Report", report.name, "query"),
			"SELECT name FROM `tabMonthly Time Allocation`",
		)

	def test_report_builder_settings_follow_the_rename(self):
		report = frappe.get_doc(
			doctype="Report",
			report_name="Test Renamed Allocation Builder",
			ref_doctype="Monthly Time Allocation",
			report_type="Report Builder",
			is_standard="No",
		).insert(ignore_permissions=True)
		settings = (
			'{"columns": [["hours", "Task Allocation"]], "order_by": "`tabTask Allocation`.`modified` desc"}'
		)
		frappe.db.set_value("Report", report.name, "json", settings)

		rename_task_allocation_to_monthly_time_allocation.execute()

		self.assertEqual(
			frappe.db.get_value("Report", report.name, "json"),
			settings.replace("Task Allocation", "Monthly Time Allocation"),
		)

	def test_allocation_reports_are_refreshed_after_the_rename(self):
		saved = next(
			report
			for report in json.loads((DATA_DIR / "report.json").read_text())
			if report.get("ref_doctype") == "Monthly Time Allocation" and report.get("query")
		)
		point_allocation_reports_at_task_allocation.execute()
		frappe.db.set_value("Report", saved["name"], "query", "SELECT name FROM `tabTask Time Distribution`")

		point_allocation_reports_at_task_allocation.execute()

		self.assertEqual(frappe.db.get_value("Report", saved["name"], "query"), saved["query"])

	def test_consultant_work_is_consultant_task_order(self):
		rename_consultant_task_to_consultant_task_order.execute()
		self.assertFalse(frappe.db.exists("DocType", "Consultant Task"))
		self.assertEqual(
			frappe.db.get_value("Workflow", "Consultant Task Approval", "document_type"),
			"Consultant Task Order",
		)
