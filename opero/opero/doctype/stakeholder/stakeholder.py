import re
from secrets import randbelow

import frappe
from frappe import _
from frappe.contacts.address_and_contact import delete_contact_and_address, load_address_and_contact
from frappe.model.document import Document
from frappe.utils import cint, cstr

from opero.opero_site.publish_status import DRAFT, LIVE, apply_publish_status_from, is_on_site
from opero.opero_site.utils import optional_url, slugify

ENTERPRISE = "Enterprise"
PARTNER = "Partner"
# Website section -> (stakeholder role that lists it, content folder). ADR-0023, ADR-0024.
WEBSITE_SECTIONS = {
	"Enterprises": (ENTERPRISE, "content/enterprises/"),
	"Partners": (PARTNER, "content/partners/"),
}


def website_roles() -> list[str]:
	return [role for role, _folder in WEBSITE_SECTIONS.values()]


def make_stakeholder_name():
	"""S + five random digits, like Contact/Supplier opaque IDs with a readable title."""
	for _attempt in range(50):
		name = f"S{randbelow(100000):05d}"
		if not frappe.db.exists("Stakeholder", name):
			return name
	frappe.throw(_("Could not allocate a unique Stakeholder ID. Try again."))


def shorten_limited(stakeholder_name: str) -> str:
	"""Trailing legal suffix Limited → Ltd, keeping capitals (LIMITED → LTD) and a closing (...)."""
	return re.sub(
		r"\blimited\b(?=[\s.,]*(\([^()]*\))?[\s.,]*$)",
		lambda match: "LTD" if match.group().isupper() else "Ltd",
		stakeholder_name,
		flags=re.IGNORECASE,
	)


def stakeholder_content_slug(stakeholder_name: str) -> str:
	"""Filename id for `content/<section>/<slug>.md`, derived from the display name."""
	return slugify(stakeholder_name)


def section_for_path(path: str) -> str | None:
	return next(
		(section for section, (_type, folder) in WEBSITE_SECTIONS.items() if path.startswith(folder)), None
	)


def listing_content_path(section: str, stakeholder_name: str) -> str | None:
	slug = stakeholder_content_slug(stakeholder_name or "")
	return f"{WEBSITE_SECTIONS[section][1]}{slug}.md" if slug else None


def get_listings(filters: dict | None = None) -> list[dict]:
	"""Website listing rows with their stakeholder's name, optionally filtered on the row."""
	rows = frappe.get_all(
		"Stakeholder Website Listing",
		filters={"parenttype": "Stakeholder", **(filters or {})},
		fields=["name", "parent", "section", "website_status"],
		order_by="parent, idx",
	)
	names = dict(
		frappe.get_all(
			"Stakeholder",
			filters={"name": ["in", list({row.parent for row in rows})]},
			fields=["name", "stakeholder_name"],
			as_list=True,
		)
	)
	return [{**row, "stakeholder_name": names[row.parent]} for row in rows if row.parent in names]


class Stakeholder(Document):
	@property
	def is_enterprise(self) -> bool:
		return ENTERPRISE in self.role_names

	def onload(self):
		load_address_and_contact(self)

	def autoname(self):
		self.name = make_stakeholder_name()

	def validate(self):
		self.stakeholder_name = cstr(self.stakeholder_name).strip()
		if not self.stakeholder_name:
			frappe.throw(_("Stakeholder Name is required."))
		shortened = shorten_limited(self.stakeholder_name)
		if shortened != self.stakeholder_name:
			self.stakeholder_name = shortened
			frappe.msgprint(_("Shortened Limited to Ltd in Stakeholder Name."), alert=True)
		self.website = optional_url(self.website, "Website")
		if not self.is_enterprise:
			self.status = None
		self.sync_website_listings()
		for listing in self.website_listings:
			self.validate_website_slug(listing.section)
			listing.sort_order = cint(listing.sort_order)
		self.apply_listing_statuses()

	@property
	def role_names(self) -> set[str]:
		return {row.stakeholder_role for row in self.stakeholder_roles}

	@property
	def website_sections(self) -> list[str]:
		"""Sections this stakeholder's roles list it in."""
		return [section for section, (role, _folder) in WEBSITE_SECTIONS.items() if role in self.role_names]

	def get_listing(self, section: str):
		return next((row for row in self.website_listings if row.section == section), None)

	def sync_website_listings(self):
		"""One listing per section the roles give; a live listing keeps its role until it is taken down."""
		wanted = self.website_sections
		for listing in list(self.website_listings):
			if listing.section in wanted:
				continue
			if listing.website_status in LIVE:
				frappe.throw(
					_("Unpublish this stakeholder from {0} and deploy before removing the {1} role.").format(
						_(listing.section), _(WEBSITE_SECTIONS[listing.section][0])
					)
				)
			self.remove(listing)
		for section in wanted:
			if not self.get_listing(section):
				self.append("website_listings", {"section": section, "website_status": DRAFT})

	def apply_listing_statuses(self):
		previous = None if self.is_new() else self.get_doc_before_save()
		for listing in self.website_listings:
			before = previous.get_listing(listing.section) if previous else None
			apply_publish_status_from(listing, before.website_status if before else "")

	def validate_website_slug(self, section: str):
		slug = stakeholder_content_slug(self.stakeholder_name)
		if not slug:
			frappe.throw(_("A stakeholder listed on the website needs a name with a letter or number."))
		other_names = frappe.get_all(
			"Stakeholder",
			filters=[["Stakeholder Website Listing", "section", "=", section], ["name", "!=", self.name]],
			pluck="stakeholder_name",
			distinct=True,
		)
		if any(stakeholder_content_slug(other) == slug for other in other_names):
			frappe.throw(
				_(
					"Another stakeholder in {0} also maps to the website slug '{1}'. Rename one of them."
				).format(_(section), slug)
			)

	def get_site_frontmatter(self, listing) -> dict:
		"""YAML frontmatter for this stakeholder's file in one website section."""
		payload = {
			"name": self.stakeholder_name,
			"order": cint(listing.sort_order),
			"active": is_on_site(listing),
		}
		if listing.section == "Partners" and self.website:
			payload["url"] = self.website
		if self.logo:
			payload["logo"] = cstr(self.logo)
		return payload

	def on_trash(self):
		if self.stakeholder_primary_contact:
			self.db_set("stakeholder_primary_contact", None)
		if self.stakeholder_primary_address:
			self.db_set("stakeholder_primary_address", None)

		delete_contact_and_address("Stakeholder", self.name)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_stakeholder_primary(doctype, txt, searchfield, start, page_len, filters):
	stakeholder = filters.get("stakeholder")
	type_doctype_name = filters.get("type")
	type_doctype = frappe.qb.DocType(type_doctype_name)
	dynamic_link = frappe.qb.DocType("Dynamic Link")

	query = (
		frappe.qb.from_(type_doctype)
		.join(dynamic_link)
		.on(type_doctype.name == dynamic_link.parent)
		.select(type_doctype.name)
		.where(
			(dynamic_link.link_name == stakeholder)
			& (dynamic_link.link_doctype == "Stakeholder")
			& (type_doctype.name.like(f"%{txt}%"))
		)
	)

	if type_doctype_name == "Contact":
		query = query.select(type_doctype.email_id)

	return query.run()
