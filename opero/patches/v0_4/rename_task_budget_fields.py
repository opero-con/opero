"""Rename the Task's budget fields: the budget table to Time Budget, and its allocated total to Total Allocated."""

import json

import frappe
from frappe.model.utils.rename_field import rename_field

FIELD_ORDER = "Task-main-field_order"
RENAMES = [
	("custom_time_allocation", "custom_budget", "Time Budget"),
	("custom_total_hours", "custom_total_allocated", "Total Allocated"),
]


def execute():
	for old, new, label in RENAMES:
		rename_task_field(old, new, label)


def rename_task_field(old, new, label):
	if not frappe.db.exists("Custom Field", f"Task-{old}"):
		return
	frappe.db.set_value("Custom Field", f"Task-{old}", {"fieldname": new, "label": label})
	frappe.rename_doc("Custom Field", f"Task-{old}", f"Task-{new}", force=True)
	frappe.clear_cache(doctype="Task")
	# A value field needs its new column before rename_field copies the values across.
	frappe.db.updatedb("Task")
	# Moves the values or child rows, property setters, insert_after links, and saved user settings.
	rename_field("Task", old, new, validate=False)
	if frappe.db.exists("Property Setter", FIELD_ORDER):
		order = json.loads(frappe.db.get_value("Property Setter", FIELD_ORDER, "value"))
		order = [new if fieldname == old else fieldname for fieldname in order]
		frappe.db.set_value("Property Setter", FIELD_ORDER, "value", json.dumps(order))
	frappe.clear_cache(doctype="Task")
