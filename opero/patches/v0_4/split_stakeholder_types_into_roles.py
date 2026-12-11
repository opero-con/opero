"""Types named like a Stakeholder Role become roles; the one other type becomes the Type (ADR-0024)."""

from collections import defaultdict

import frappe

from opero.opero.doctype.stakeholder.stakeholder import WEBSITE_SECTIONS

OLD_CHILD = "Stakeholder Type Detail"


def execute():
	ensure_website_roles()
	if not frappe.db.table_exists(OLD_CHILD):
		return
	apply_old_types(
		frappe.db.sql(
			f"SELECT parent, stakeholder_type FROM `tab{OLD_CHILD}` WHERE parenttype = 'Stakeholder' ORDER BY parent, idx",
			as_dict=True,
		)
	)
	frappe.delete_doc("DocType", OLD_CHILD, force=True, ignore_permissions=True, ignore_missing=True)
	frappe.db.sql_ddl(f"DROP TABLE IF EXISTS `tab{OLD_CHILD}`")
	frappe.db.delete("Stakeholder Type", {"name": ["in", role_names()]})
	frappe.clear_cache(doctype="Stakeholder")


def apply_old_types(rows) -> None:
	"""Types that are roles move to Roles and the one other type becomes the Type; several other types stop the patch."""
	is_role = set(role_names())
	roles, types = defaultdict(list), defaultdict(list)
	for row in rows:
		bucket = roles if row.stakeholder_type in is_role else types
		if row.stakeholder_type not in bucket[row.parent]:
			bucket[row.parent].append(row.stakeholder_type)
	clashes = sorted(name for name, names in types.items() if len(names) > 1)
	if clashes:
		frappe.throw(
			f"These stakeholders have more than one type that is not a role: {', '.join(clashes)}. "
			"Add a Stakeholder Role for each type that is a relationship, such as Funder, "
			"or keep one type, then migrate again."
		)
	for name, names in roles.items():
		insert_roles(name, names)
	for name, (stakeholder_type,) in types.items():
		frappe.db.set_value("Stakeholder", name, "stakeholder_type", stakeholder_type, update_modified=False)


def website_roles() -> list[str]:
	return [role for role, _folder in WEBSITE_SECTIONS.values()]


def role_names() -> list[str]:
	return frappe.get_all("Stakeholder Role", pluck="name")


def ensure_website_roles():
	"""Each website section is listed by one stakeholder role."""
	for role in website_roles():
		if not frappe.db.exists("Stakeholder Role", role):
			frappe.get_doc({"doctype": "Stakeholder Role", "stakeholder_role": role}).insert(
				ignore_permissions=True
			)


def insert_roles(stakeholder: str, role_names: list[str]) -> None:
	existing = set(
		frappe.get_all("Stakeholder Role Detail", filters={"parent": stakeholder}, pluck="stakeholder_role")
	)
	for idx, role in enumerate(
		(role for role in role_names if role not in existing), start=len(existing) + 1
	):
		frappe.get_doc(
			{
				"doctype": "Stakeholder Role Detail",
				"parent": stakeholder,
				"parenttype": "Stakeholder",
				"parentfield": "stakeholder_roles",
				"stakeholder_role": role,
				"idx": idx,
			}
		).db_insert()
