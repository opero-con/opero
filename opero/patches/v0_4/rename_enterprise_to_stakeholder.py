"""Rename Enterprise to Stakeholder and give existing records the Enterprise role (ADR-0022, ADR-0024)."""

import frappe
from frappe.model.utils.rename_field import rename_field

from opero.patches.v0_4.rename_doctype_in_reports import rename_doctype_in_reports
from opero.patches.v0_4.split_stakeholder_types_into_roles import ensure_website_roles, insert_roles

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
	for doctype in ("stakeholder_type", "stakeholder_role", "stakeholder_role_detail", "stakeholder"):
		frappe.reload_doc("opero", "doctype", doctype)
	for old, new in RENAMED_FIELDS.items():
		if frappe.db.has_column("Stakeholder", old):
			rename_field("Stakeholder", old, new)
			frappe.db.sql_ddl(f"ALTER TABLE `tabStakeholder` DROP COLUMN `{old}`")
	ensure_website_roles()
	give_stakeholders_without_a_role_the_enterprise_role()
	relabel_desk_links()
	frappe.clear_cache(doctype="Stakeholder")


def give_stakeholders_without_a_role_the_enterprise_role():
	with_role = set(
		frappe.get_all("Stakeholder Role Detail", filters={"parenttype": "Stakeholder"}, pluck="parent")
	)
	for name in frappe.get_all("Stakeholder", pluck="name"):
		if name not in with_role:
			insert_roles(name, ["Enterprise"])


def relabel_desk_links():
	"""The rename points desk links at Stakeholder; the generic "Enterprise" label follows it."""
	for doctype in ("Workspace Link", "Sidebar Item"):
		frappe.db.set_value(
			doctype, {"link_to": "Stakeholder", "label": "Enterprise"}, "label", "Stakeholder"
		)
