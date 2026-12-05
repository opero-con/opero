"""Show Logged Hours and Total Allocated in the Task's Actual section, at its left and right ends, with short labels."""

import json

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

FIELD_ORDER = "Task-main-field_order"
REMOVED = [
	"custom_section_break_j05yn",
	"custom_column_break_ae32n",
	"custom_column_break_ufexe",
	"custom_column_break_z6hhj",
]
ACTUAL_SECTION = [
	"sb_actual",
	"column_break_15",
	"actual_time",
	"custom_column_break_zu0xk",
	"act_start_date",
	"custom_column_break_3f22m",
	"act_end_date",
	"custom_column_break_dxhoi",
	"custom_total_allocated",
]
LABELS = {"actual_time": "Logged Hours", "act_start_date": "First Log Date", "act_end_date": "Last Log Date"}


def execute():
	if not frappe.db.exists("Custom Field", "Task-custom_total_allocated"):
		return
	for fieldname in REMOVED:
		if frappe.db.exists("Custom Field", f"Task-{fieldname}"):
			frappe.delete_doc("Custom Field", f"Task-{fieldname}", force=True, ignore_permissions=True)
	anchor = "custom_budget"
	for previous, fieldname in zip(["custom_budget", *ACTUAL_SECTION], ACTUAL_SECTION, strict=False):
		if frappe.db.exists("Custom Field", f"Task-{fieldname}"):
			frappe.db.set_value("Custom Field", f"Task-{fieldname}", "insert_after", previous)
	if frappe.db.exists("Property Setter", FIELD_ORDER):
		order = json.loads(frappe.db.get_value("Property Setter", FIELD_ORDER, "value"))
		order = [field for field in order if field not in REMOVED + ACTUAL_SECTION]
		position = order.index(anchor) + 1
		order[position:position] = ACTUAL_SECTION
		frappe.db.set_value("Property Setter", FIELD_ORDER, "value", json.dumps(order))
	for fieldname, label in LABELS.items():
		if frappe.db.exists("Property Setter", f"Task-{fieldname}-label"):
			frappe.db.set_value("Property Setter", f"Task-{fieldname}-label", "value", label)
		else:
			make_property_setter("Task", fieldname, "label", label, "Data", validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Task")
