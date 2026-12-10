"""Shorten the Timesheet Time Logs table label, which explains decimal hours."""

import frappe

from opero.patches.v0_4.show_timesheet_employee_name import _set_property

HOURS_HELP = "Hours as decimals: 1.5 = 1 h 30 min"


def execute():
	if not frappe.db.exists("DocType", "Timesheet"):
		return
	_set_property("time_logs", "label", HOURS_HELP, "Data")
	frappe.clear_cache(doctype="Timesheet")
