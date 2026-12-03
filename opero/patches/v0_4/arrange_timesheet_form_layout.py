"""Arrange the Timesheet form in the order people fill it in."""

import json

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

FIELD_ORDER = "Timesheet-main-field_order"
NOTES_SECTION = ["section_break_18", "note", "amended_from"]


def execute():
	make_property_setter(
		"Timesheet", "total_hours", "label", "Total", "Data", validate_fields_for_doctype=False
	)
	if frappe.db.exists("Property Setter", FIELD_ORDER):
		move_notes_below_total()
	frappe.clear_cache(doctype="Timesheet")


def move_notes_below_total():
	order = [fieldname for fieldname in get_field_order() if fieldname not in NOTES_SECTION]
	position = order.index("total_hours") + 1
	order[position:position] = NOTES_SECTION
	if "billing_tab" not in order:
		# Frappe places an unlisted tab right after total_hours, which would pull Notes into Billing.
		order.insert(position + len(NOTES_SECTION), "billing_tab")
	frappe.db.set_value("Property Setter", FIELD_ORDER, "value", json.dumps(order))


def get_field_order():
	return json.loads(frappe.db.get_value("Property Setter", FIELD_ORDER, "value"))
