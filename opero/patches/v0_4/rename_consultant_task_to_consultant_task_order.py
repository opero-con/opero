"""Consultant Task is a work order paid per day at an agreed rate, so it becomes Consultant Task Order (ADR-0021)."""

import frappe

from opero.patches.v0_4.rename_doctype_in_reports import rename_doctype_in_reports


def execute():
	if frappe.db.exists("DocType", "Consultant Task") and not frappe.db.exists(
		"DocType", "Consultant Task Order"
	):
		frappe.rename_doc("DocType", "Consultant Task", "Consultant Task Order", force=True)
	rename_doctype_in_reports("Consultant Task", "Consultant Task Order")
