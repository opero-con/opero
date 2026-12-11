"""Rename Enterprise to Stakeholder and give existing records the Enterprise type (ADR-0022)."""

import frappe
from frappe.model.utils.rename_field import rename_field

from opero.patches.v0_4.rename_doctype_in_reports import rename_doctype_in_reports

RENAMED_FIELDS = {
	"enterprise_name": "stakeholder_name",
	"enterprise_primary_address": "stakeholder_primary_address",
	"enterprise_primary_contact": "stakeholder_primary_contact",
}


def execute():
	if frappe.db.exists("DocType", "Enterprise") and not frappe.db.exists("DocType", "Stakeholder"):
		# Moves the table, Contact and Address links, logo attachments, versions and comments.
		frappe.rename_doc("DocType", "Enterprise", "Stakeholder", force=True)
	rename_doctype_in_reports("Enterprise", "Stakeholder")
	for doctype in ("stakeholder_type", "stakeholder_type_detail", "stakeholder"):
		frappe.reload_doc("opero", "doctype", doctype)
	for old, new in RENAMED_FIELDS.items():
		if frappe.db.has_column("Stakeholder", old):
			rename_field("Stakeholder", old, new)
			frappe.db.sql_ddl(f"ALTER TABLE `tabStakeholder` DROP COLUMN `{old}`")
	ensure_enterprise_type()
	give_untyped_stakeholders_the_enterprise_type()
	relabel_desk_links()
	frappe.clear_cache(doctype="Stakeholder")


def ensure_enterprise_type():
	"""Website publishing and loading need the Enterprise type."""
	if not frappe.db.exists("Stakeholder Type", "Enterprise"):
		frappe.get_doc({"doctype": "Stakeholder Type", "stakeholder_type": "Enterprise"}).insert(
			ignore_permissions=True
		)


def give_untyped_stakeholders_the_enterprise_type():
	typed = set(
		frappe.get_all("Stakeholder Type Detail", filters={"parenttype": "Stakeholder"}, pluck="parent")
	)
	for name in frappe.get_all("Stakeholder", pluck="name"):
		if name in typed:
			continue
		frappe.get_doc(
			{
				"doctype": "Stakeholder Type Detail",
				"parent": name,
				"parenttype": "Stakeholder",
				"parentfield": "stakeholder_types",
				"stakeholder_type": "Enterprise",
				"idx": 1,
			}
		).db_insert()


def relabel_desk_links():
	"""The rename points desk links at Stakeholder; the generic "Enterprise" label follows it."""
	for doctype in ("Workspace Link", "Sidebar Item"):
		frappe.db.set_value(
			doctype, {"link_to": "Stakeholder", "label": "Enterprise"}, "label", "Stakeholder"
		)
