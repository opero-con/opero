"""Put the Task's Time Budget table back above the Actual section where the layout patch left it below."""

import json
from itertools import pairwise

import frappe

FIELD_ORDER = "Task-main-field_order"
TIME_BUDGET = ["custom_section_break_tktk3", "custom_allocation_grid", "custom_budget"]


def execute():
	if not frappe.db.exists("Property Setter", FIELD_ORDER):
		return
	order = json.loads(frappe.db.get_value("Property Setter", FIELD_ORDER, "value"))
	if "sb_actual" not in order:
		return
	order = [field for field in order if field not in TIME_BUDGET]
	position = order.index("sb_actual")
	order[position:position] = TIME_BUDGET
	frappe.db.set_value("Property Setter", FIELD_ORDER, "value", json.dumps(order))
	for previous, fieldname in pairwise(TIME_BUDGET):
		frappe.db.set_value("Custom Field", f"Task-{fieldname}", "insert_after", previous)
	frappe.clear_cache(doctype="Task")
