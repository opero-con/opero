"""Make the project own its rate factor: a Track costs setting, and no rate factor picker on timesheets."""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

PICKER = "custom_pb_rate"
TIMESHEET_FIELD_ORDER = "Timesheet-main-field_order"
DESCRIPTION = "Warns on timesheet submit about hours with no personnel rate on this project."


def execute():
	add_track_costs()
	remove_timesheet_picker()
	if frappe.db.exists("DocType", "Timesheet Detail"):
		make_property_setter(
			"Timesheet Detail", "activity_type", "read_only", "1", "Check", validate_fields_for_doctype=False
		)
	frappe.clear_cache(doctype="Timesheet")


def add_track_costs():
	is_new = not frappe.db.exists("Custom Field", "Project-custom_track_costs")
	create_custom_fields(
		{
			"Project": [
				{
					"fieldname": "custom_track_costs",
					"label": "Track costs",
					"fieldtype": "Check",
					"default": "1",
					"insert_after": "project_details",
					"description": DESCRIPTION,
				},
			]
		},
		update=True,
	)
	if is_new and frappe.db.has_column("Activity Type", "custom_project"):
		frappe.db.sql(
			"""
			UPDATE `tabProject` project
			SET project.custom_track_costs = EXISTS (
				SELECT 1 FROM `tabActivity Type` rate_factor WHERE rate_factor.custom_project = project.name
			)
			"""
		)
	frappe.clear_cache(doctype="Project")


def remove_timesheet_picker():
	name = f"Timesheet-{PICKER}"
	if not frappe.db.exists("Custom Field", name):
		return
	previous = frappe.db.get_value("Custom Field", name, "insert_after")
	frappe.db.set_value("Custom Field", {"dt": "Timesheet", "insert_after": PICKER}, "insert_after", previous)
	if frappe.db.exists("Property Setter", TIMESHEET_FIELD_ORDER):
		order = json.loads(frappe.db.get_value("Property Setter", TIMESHEET_FIELD_ORDER, "value"))
		frappe.db.set_value(
			"Property Setter",
			TIMESHEET_FIELD_ORDER,
			"value",
			json.dumps([field for field in order if field != PICKER]),
		)
	frappe.delete_doc("Custom Field", name, force=True, ignore_permissions=True)
