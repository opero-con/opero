"""Keep the generated task-log start beside Standard Working Hours in HR Settings."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from opero.events.timesheet import DEFAULT_WORK_DAY_START


def execute():
	create_custom_fields(
		{
			"HR Settings": [
				{
					"fieldname": "custom_work_day_starts_at",
					"label": "Timesheet starts at",
					"fieldtype": "Time",
					"insert_after": "standard_working_hours",
					"default": DEFAULT_WORK_DAY_START,
					"reqd": 1,
					"description": "",
				}
			]
		}
	)
	frappe.clear_cache(doctype="HR Settings")
	# Read the document: get_single_value reads an empty Time field as midnight.
	if frappe.get_single("HR Settings").get("custom_work_day_starts_at") in (None, ""):
		frappe.db.set_single_value("HR Settings", "custom_work_day_starts_at", DEFAULT_WORK_DAY_START)
		frappe.clear_cache(doctype="HR Settings")
