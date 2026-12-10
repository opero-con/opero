"""Hide the Timesheet Title field, which ERPNext no longer fills, on the form and in the list."""

import json

import frappe

from opero.patches.v0_4.show_timesheet_employee_name import _delete_property, _set_property


def execute():
	if not frappe.db.exists("DocType", "Timesheet"):
		return
	_set_property("title", "hidden", "1", "Check")
	_delete_property("Timesheet-title-in_list_view")
	remove_title_from_list_view_settings()
	frappe.clear_cache(doctype="Timesheet")


def remove_title_from_list_view_settings():
	fields = frappe.db.get_value("List View Settings", "Timesheet", "fields")
	if not fields:
		return
	columns = json.loads(fields)
	kept = [column for column in columns if column.get("fieldname") != "title"]
	if len(kept) != len(columns):
		frappe.db.set_value("List View Settings", "Timesheet", "fields", json.dumps(kept))
