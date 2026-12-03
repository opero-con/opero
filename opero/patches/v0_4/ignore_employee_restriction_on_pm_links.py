"""Let personnel restricted to their own Employee open records that name their Project Manager.

`add_standard_doctype_custom_fields` already ran on existing sites, so the new
`ignore_user_permissions` value in its JSON only reaches them through this patch.
"""

import frappe

PM_LINKS = {
	"Timesheet-custom_project_manager": "Timesheet",
	"Project-custom_project_manager": "Project",
}


def execute():
	for name, doctype in PM_LINKS.items():
		if frappe.db.exists("Custom Field", name):
			frappe.db.set_value("Custom Field", name, "ignore_user_permissions", 1)
			frappe.clear_cache(doctype=doctype)
