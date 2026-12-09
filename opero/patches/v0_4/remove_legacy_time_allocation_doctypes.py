"""Remove Project Time Allocation and Task Time Distribution with their tables (ADR-0021).

Migrate deletes a DocType whose files are gone but keeps its table, so the tables and the
customizations, scripts and links that point at these DocTypes are removed here.
"""

import frappe

DOCTYPES = (
	"Project Time Allocation",
	"Time Allocation Detail",
	"Task Time Distribution",
	"Task Time Distribution Spread",
)
COPY_PATCH = "opero.patches.v0_4.copy_task_time_distribution_to_task_allocation"


def execute():
	if (
		frappe.db.table_exists("Task Time Distribution")
		and frappe.db.count("Task Time Distribution")
		and not frappe.db.exists("Patch Log", {"patch": COPY_PATCH})
	):
		frappe.throw(
			"Task Time Distribution rows were never copied to Monthly Time Allocation. "
			"Migrate to opero 0.3.14 first, then to this version."
		)
	frappe.db.delete("Property Setter", {"doc_type": ("in", DOCTYPES)})
	frappe.db.delete("Client Script", {"dt": ("in", DOCTYPES)})
	frappe.db.delete("Server Script", {"reference_doctype": ("in", DOCTYPES)})
	frappe.db.delete("DocType Link", {"link_doctype": ("in", DOCTYPES)})
	frappe.db.set_value("Dashboard Chart", {"document_type": ("in", DOCTYPES)}, "document_type", None)
	for doctype in DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			frappe.delete_doc("DocType", doctype, force=True, ignore_permissions=True)
		frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{doctype}`")
