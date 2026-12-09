"""Rewrite a renamed DocType inside saved reports, which `frappe.rename_doc` leaves untouched."""

import frappe


def rename_doctype_in_reports(old, new):
	"""Rewrite `tabOld` in queries and settings, and "Old" in Report Builder settings, keeping site edits."""
	for column, old_text, new_text in (
		("query", f"`tab{old}`", f"`tab{new}`"),
		("json", f"`tab{old}`", f"`tab{new}`"),
		("json", f'"{old}"', f'"{new}"'),
	):
		frappe.db.sql(
			f"UPDATE `tabReport` SET `{column}` = REPLACE(`{column}`, %s, %s) WHERE `{column}` LIKE %s",
			(old_text, new_text, f"%{old_text}%"),
		)
