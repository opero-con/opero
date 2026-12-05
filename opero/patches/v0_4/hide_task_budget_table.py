"""Hide the Task's budget rows; the Time Budget table above shows and edits them."""

import frappe


def execute():
	if frappe.db.exists("Custom Field", "Task-custom_budget"):
		frappe.db.set_value("Custom Field", "Task-custom_budget", {"hidden": 1, "label": "Time Budget"})
		frappe.clear_cache(doctype="Task")
