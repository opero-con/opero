"""Narrow From Time to its content and label the hours column Hours, not Hrs."""

import frappe

from opero.patches.v0_4 import reset_timesheet_saved_grid_columns, set_timesheet_log_grid_columns


def execute():
	if not frappe.db.exists("DocType", "Timesheet Detail"):
		return
	set_timesheet_log_grid_columns._set_property("hours", "label", "Hours", "Data")
	set_timesheet_log_grid_columns.execute()
	reset_timesheet_saved_grid_columns.execute()
