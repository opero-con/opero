import frappe
from frappe import _
from frappe.model.document import Document

from opero.opero.doctype.stakeholder.stakeholder import website_roles


class StakeholderRole(Document):
	def before_rename(self, old, new, merge=False):
		self.keep_website_role(old)

	def on_trash(self):
		self.keep_website_role(self.name)

	def keep_website_role(self, role: str):
		"""Website sections and the enterprise Status look these roles up by name."""
		if role in website_roles():
			frappe.throw(
				_("{0} lists stakeholders on the website, so it cannot be renamed or deleted.").format(role)
			)
