"""Remove the unused WASH Personnel consultant roster and the lists only it used.

Migrate deletes a DocType whose files are gone but keeps its table, so the tables and the
customizations, scripts and links that point at these DocTypes are removed here.
"""

import frappe

DOCTYPES = (
	"WASH Personnel",
	"WASH Expert Profile",
	"WASH Expertise Area",
	"WASH Competency Category",
)
# Contacts may still link to the roster under its name before the v0_2 rename.
LINKED_NAMES = ("WASH Personnel", "WaSH Personnel")


def execute():
	for doctype in DOCTYPES:
		if frappe.db.table_exists(doctype) and frappe.db.count(doctype):
			frappe.throw(f"{doctype} has records. Move or delete them before migrating to this version.")
	frappe.db.delete("Dynamic Link", {"link_doctype": ("in", LINKED_NAMES)})
	frappe.db.delete("Property Setter", {"doc_type": ("in", DOCTYPES)})
	frappe.db.delete("Client Script", {"dt": ("in", DOCTYPES)})
	frappe.db.delete("Server Script", {"reference_doctype": ("in", DOCTYPES)})
	frappe.db.delete("DocType Link", {"link_doctype": ("in", DOCTYPES)})
	for doctype in DOCTYPES:
		if frappe.db.exists("DocType", doctype):
			frappe.delete_doc("DocType", doctype, force=True, ignore_permissions=True)
		frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{doctype}`")
