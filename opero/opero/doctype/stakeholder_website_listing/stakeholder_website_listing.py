import frappe
from frappe.model.document import Document


class StakeholderWebsiteListing(Document):
	"""One website section a stakeholder is listed in, published on its own (ADR-0023)."""

	@property
	def stakeholder(self):
		return getattr(self, "parent_doc", None) or frappe.get_doc("Stakeholder", self.parent)

	def to_site_frontmatter(self) -> dict:
		return self.stakeholder.get_site_frontmatter(self)
