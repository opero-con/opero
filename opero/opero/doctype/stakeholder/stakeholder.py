from secrets import randbelow

import frappe
from frappe import _
from frappe.contacts.address_and_contact import delete_contact_and_address, load_address_and_contact
from frappe.model.document import Document
from frappe.utils import cint, cstr

from opero.opero_site.publish_status import LIVE, apply_publish_status, get_publish_status, is_on_site
from opero.opero_site.utils import optional_url, slugify

ENTERPRISE = "Enterprise"


def make_stakeholder_name():
	"""S + five random digits, like Contact/Supplier opaque IDs with a readable title."""
	for _attempt in range(50):
		name = f"S{randbelow(100000):05d}"
		if not frappe.db.exists("Stakeholder", name):
			return name
	frappe.throw(_("Could not allocate a unique Stakeholder ID. Try again."))


def enterprise_content_slug(stakeholder_name: str) -> str:
	"""Filename id for `content/enterprises/<slug>.md`, derived from the display name."""
	return slugify(stakeholder_name)


def get_enterprise_names() -> list[str]:
	"""Stakeholders whose types include Enterprise: the ones the website lists."""
	return frappe.get_all(
		"Stakeholder",
		filters=[["Stakeholder Type Detail", "stakeholder_type", "=", ENTERPRISE]],
		pluck="name",
		distinct=True,
	)


def is_enterprise(doc) -> bool:
	"""Whether the stakeholder's types include Enterprise, from its rows when loaded, else the database."""
	if isinstance(doc, Document):
		return any(row.stakeholder_type == ENTERPRISE for row in doc.stakeholder_types)
	return bool(
		frappe.db.exists(
			"Stakeholder Type Detail",
			{"parenttype": "Stakeholder", "parent": doc.name, "stakeholder_type": ENTERPRISE},
		)
	)


class Stakeholder(Document):
	@property
	def is_enterprise(self) -> bool:
		return is_enterprise(self)

	def onload(self):
		load_address_and_contact(self)

	def autoname(self):
		self.name = make_stakeholder_name()

	def validate(self):
		self.stakeholder_name = cstr(self.stakeholder_name).strip()
		if not self.stakeholder_name:
			frappe.throw(_("Stakeholder Name is required."))
		self.website = optional_url(self.website, "Website")
		self.sort_order = cint(self.sort_order)
		if self.is_enterprise:
			self.validate_website_slug()
		else:
			self.clear_enterprise_fields()
		apply_publish_status(self)

	def validate_website_slug(self):
		slug = enterprise_content_slug(self.stakeholder_name)
		if not slug:
			frappe.throw(_("An enterprise's name must contain at least one letter or number."))
		other_names = frappe.get_all(
			"Stakeholder",
			filters=[
				["Stakeholder Type Detail", "stakeholder_type", "=", ENTERPRISE],
				["name", "!=", self.name],
			],
			pluck="stakeholder_name",
			distinct=True,
		)
		for other_name in other_names:
			if enterprise_content_slug(other_name) == slug:
				frappe.throw(
					_(
						"Another enterprise's name also maps to the website slug '{0}'. Rename one of them."
					).format(slug)
				)

	def clear_enterprise_fields(self):
		"""Only enterprises publish or have a lifecycle; a live one keeps the type so its page is not orphaned."""
		if get_publish_status(self) in LIVE:
			frappe.throw(_("Unpublish this enterprise and deploy before removing the Enterprise type."))
		self.show_on_website = 0
		self.status = None

	def to_site_frontmatter(self) -> dict:
		"""YAML frontmatter for opero-content `content/enterprises/<slug>.md`."""
		payload = {
			"name": self.stakeholder_name,
			"order": cint(self.sort_order),
			"active": is_on_site(self),
		}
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
