"""Remove the Task's hidden Total Allocated Days; Total Allocated is shown in days when the budget unit is days."""

import json

import frappe

FIELD = "custom_total_days"
FIELD_ORDER = "Task-main-field_order"


def execute():
	name = f"Task-{FIELD}"
	if not frappe.db.exists("Custom Field", name):
		return
	previous = frappe.db.get_value("Custom Field", name, "insert_after")
	frappe.db.set_value("Custom Field", {"dt": "Task", "insert_after": FIELD}, "insert_after", previous)
	if frappe.db.exists("Property Setter", FIELD_ORDER):
		order = json.loads(frappe.db.get_value("Property Setter", FIELD_ORDER, "value"))
		frappe.db.set_value(
			"Property Setter", FIELD_ORDER, "value", json.dumps([field for field in order if field != FIELD])
		)
	frappe.delete_doc("Custom Field", name, force=True, ignore_permissions=True)
	frappe.clear_cache(doctype="Task")
