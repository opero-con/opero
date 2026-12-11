import frappe

from opero.mailing.membership import MEMBER, link_members


def execute():
	"""Link members added from a Contact, a standalone add or an import to the Contact using their email."""
	if not frappe.get_meta(MEMBER).has_field("custom_contact"):
		return
	for email in frappe.get_all(
		MEMBER, filters={"custom_contact": ["is", "not set"]}, pluck="email", distinct=True
	):
		link_members(email)
