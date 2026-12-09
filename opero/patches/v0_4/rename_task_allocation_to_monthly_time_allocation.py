"""Task Allocation holds one person's hours on a task for one month, so it becomes Monthly Time Allocation (ADR-0021).

Renaming the DocType renames its table and every link to it; saved reports are rewritten in place.
"""

import frappe

from opero.patches.v0_4.rename_doctype_in_reports import rename_doctype_in_reports


def execute():
	if frappe.db.exists("DocType", "Task Allocation") and not frappe.db.exists(
		"DocType", "Monthly Time Allocation"
	):
		frappe.rename_doc("DocType", "Task Allocation", "Monthly Time Allocation", force=True)
	rename_doctype_in_reports("Task Allocation", "Monthly Time Allocation")
