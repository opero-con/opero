"""Publish stakeholders per website section and make partners stakeholders (ADR-0023)."""

import frappe

from opero.opero.doctype.stakeholder.stakeholder import stakeholder_content_slug

LISTING_FIELDS = ("show_on_website", "website_status", "sort_order")
PARTNER_FIELDS = ["name", "partner_name", "url", "logo", *LISTING_FIELDS]


def execute():
	ensure_website_types()
	move_enterprise_publishing()
	if frappe.db.exists("DocType", "Partner"):
		for partner in frappe.get_all("Partner", fields=PARTNER_FIELDS, order_by="creation"):
			move_partner(partner)
		frappe.delete_doc("DocType", "Partner", force=True, ignore_permissions=True)
	frappe.db.sql_ddl("DROP TABLE IF EXISTS `tabPartner`")
	frappe.clear_cache(doctype="Stakeholder")


def ensure_website_types():
	"""Each website section is listed by one stakeholder type."""
	for stakeholder_type in ("Enterprise", "Partner"):
		if not frappe.db.exists("Stakeholder Type", stakeholder_type):
			frappe.get_doc({"doctype": "Stakeholder Type", "stakeholder_type": stakeholder_type}).insert(
				ignore_permissions=True
			)


def move_enterprise_publishing():
	"""Copy each enterprise's Publish, status and order into its Enterprises listing, then drop the columns."""
	if not frappe.db.has_column("Stakeholder", "website_status"):
		return
	enterprises = frappe.get_all(
		"Stakeholder Type Detail",
		filters={"parenttype": "Stakeholder", "stakeholder_type": "Enterprise"},
		pluck="parent",
	)
	listed = set(
		frappe.get_all("Stakeholder Website Listing", filters={"section": "Enterprises"}, pluck="parent")
	)
	columns = ", ".join(f"`{field}`" for field in LISTING_FIELDS)
	for name in set(enterprises) - listed:
		values = frappe.db.sql(f"SELECT {columns} FROM `tabStakeholder` WHERE name = %s", name, as_dict=True)[
			0
		]
		insert_listing(name, "Enterprises", values)
	for field in LISTING_FIELDS:
		frappe.db.sql_ddl(f"ALTER TABLE `tabStakeholder` DROP COLUMN `{field}`")


def insert_listing(stakeholder: str, section: str, values: dict) -> None:
	frappe.get_doc(
		{
			"doctype": "Stakeholder Website Listing",
			"parent": stakeholder,
			"parenttype": "Stakeholder",
			"parentfield": "website_listings",
			"section": section,
			"show_on_website": values.show_on_website,
			"website_status": values.website_status or "Draft",
			"sort_order": values.sort_order,
			"idx": len(frappe.get_all("Stakeholder Website Listing", filters={"parent": stakeholder})) + 1,
		}
	).db_insert()


def move_partner(partner) -> None:
	"""Merge into the stakeholder with the same slug, or become a stakeholder that keeps the partner ID.

	A partner whose slug already has a Partners listing is a duplicate of the same website file;
	the first one moved keeps the listing.
	"""
	target = matching_stakeholder(partner.partner_name)
	doc = frappe.get_doc("Stakeholder", target) if target else None
	if not (doc and doc.get_listing("Partners")):
		doc = save_partner_stakeholder(doc, partner)
	frappe.db.set_value(
		"File",
		{"attached_to_doctype": "Partner", "attached_to_name": partner.name},
		{"attached_to_doctype": "Stakeholder", "attached_to_name": doc.name},
	)


def save_partner_stakeholder(doc, partner):
	if doc:
		doc.website = doc.website or partner.url
		doc.logo = doc.logo or partner.logo
	else:
		doc = frappe.new_doc("Stakeholder")
		doc.update({"stakeholder_name": partner.partner_name, "website": partner.url, "logo": partner.logo})
	if not any(row.stakeholder_type == "Partner" for row in doc.stakeholder_types):
		doc.append("stakeholder_types", {"stakeholder_type": "Partner"})
	doc.append(
		"website_listings", {"section": "Partners", **{field: partner[field] for field in LISTING_FIELDS}}
	)
	previous_syncing = frappe.flags.opero_site_syncing
	# Keep the partner's website status as it is; nothing new is queued for deploy.
	frappe.flags.opero_site_syncing = True
	try:
		if doc.is_new():
			doc.insert(ignore_permissions=True, set_name=partner.name)
		else:
			doc.save(ignore_permissions=True)
	finally:
		frappe.flags.opero_site_syncing = previous_syncing
	return doc


def matching_stakeholder(partner_name: str) -> str | None:
	slug = stakeholder_content_slug(partner_name)
	return next(
		(
			row.name
			for row in frappe.get_all("Stakeholder", fields=["name", "stakeholder_name"])
			if stakeholder_content_slug(row.stakeholder_name) == slug
		),
		None,
	)
