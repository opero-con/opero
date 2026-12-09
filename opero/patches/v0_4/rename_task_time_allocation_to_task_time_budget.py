"""Task Time Allocation holds each person's task budget, so it becomes Task Time Budget (ADR-0021)."""

import frappe

from opero.patches.v0_4.rename_doctype_in_reports import rename_doctype_in_reports


def execute():
	if frappe.db.exists("DocType", "Task Time Allocation") and not frappe.db.exists(
		"DocType", "Task Time Budget"
	):
		frappe.rename_doc("DocType", "Task Time Allocation", "Task Time Budget", force=True)
	rename_doctype_in_reports("Task Time Allocation", "Task Time Budget")
