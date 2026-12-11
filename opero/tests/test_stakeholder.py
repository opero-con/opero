import frappe
from frappe.tests.utils import FrappeTestCase

from opero.opero.doctype.stakeholder.stakeholder import get_stakeholder_primary
from opero.opero_site.publish import content_path_for, pending_from_status
from opero.patches.v0_4.rename_enterprise_to_stakeholder import (
	give_untyped_stakeholders_the_enterprise_type,
)


class TestStakeholder(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("stakeholder_test")
		self.prefix = "_Stakeholder Test " + frappe.generate_hash(length=8)
		if not frappe.db.exists("Stakeholder Type", "Utility"):
			frappe.get_doc({"doctype": "Stakeholder Type", "stakeholder_type": "Utility"}).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="stakeholder_test")

	def make_stakeholder(self, name, types=("Enterprise",), **fields):
		return frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_name": name,
				"stakeholder_types": [{"stakeholder_type": stakeholder_type} for stakeholder_type in types],
				**fields,
			}
		).insert()

	def test_logo_is_the_native_form_image(self):
		meta = frappe.get_meta("Stakeholder")
		self.assertEqual(meta.image_field, "logo")
		self.assertEqual(meta.get_field(meta.image_field).fieldtype, "Attach Image")
		self.assertFalse(meta.has_field("image"))
		stakeholder = self.make_stakeholder(
			"Logo Profile Test", status="Onboarded", logo="/files/stakeholder-logo.png"
		)
		stakeholder.reload()
		self.assertEqual(stakeholder.get(meta.image_field), stakeholder.to_site_frontmatter()["logo"])

	def test_new_stakeholders_get_s_ids_and_native_contact_links(self):
		stakeholder = self.make_stakeholder(self.prefix, status="Onboarded")
		self.assertRegex(stakeholder.name, r"^S\d{5}$")
		self.assertEqual(stakeholder.stakeholder_kind, "Organization")
		link = {
			"link_doctype": "Stakeholder",
			"link_name": stakeholder.name,
			"link_title": stakeholder.stakeholder_name,
		}
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": self.prefix,
				"email_ids": [{"email_id": "stakeholder@example.test", "is_primary": 1}],
				"links": [link],
			}
		).insert()
		address = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": self.prefix,
				"address_type": "Office",
				"address_line1": "Example Road",
				"city": "Nairobi",
				"links": [link],
			}
		).insert()

		stakeholder.stakeholder_primary_contact = contact.name
		stakeholder.stakeholder_primary_address = address.name
		stakeholder.save()
		stakeholder.reload()
		stakeholder.run_method("onload")

		self.assertEqual(stakeholder.get("__onload").contact_list[0].name, contact.name)
		self.assertEqual(stakeholder.get("__onload").addr_list[0].name, address.name)
		for doctype, expected in (("Contact", contact.name), ("Address", address.name)):
			found = get_stakeholder_primary(
				doctype, self.prefix, "name", 0, 20, {"stakeholder": stakeholder.name, "type": doctype}
			)
			self.assertEqual(found[0][0], expected)

	def test_enterprise_name_colliding_with_website_slug_is_rejected(self):
		self.make_stakeholder(f"{self.prefix} Acme")
		with self.assertRaises(frappe.ValidationError):
			self.make_stakeholder(f"{self.prefix}, Acme!")

	def test_other_types_share_names_and_never_reach_the_website(self):
		self.make_stakeholder(f"{self.prefix} Acme")
		utility = self.make_stakeholder(f"{self.prefix}, Acme!", types=("Utility",))
		self.assertIsNone(content_path_for(utility))
		self.assertFalse(utility.status)
		queued = self.make_stakeholder(f"{self.prefix} Funded", types=("Utility",), show_on_website=1)
		self.assertEqual((queued.show_on_website, queued.website_status), (0, "Draft"))

	def test_an_organization_can_have_several_types(self):
		both = self.make_stakeholder(self.prefix, types=("Enterprise", "Utility"), show_on_website=1)
		self.assertTrue(both.is_enterprise)
		self.assertTrue(content_path_for(both).startswith("content/enterprises/"))
		self.assertIn(
			{"path": content_path_for(both), "action": "update"},
			pending_from_status(),
		)

	def test_enterprise_type_stays_until_unpublished(self):
		live = self.make_stakeholder(self.prefix, show_on_website=1)
		live.db_set("website_status", "Published")
		live.reload()
		live.stakeholder_types = []
		live.append("stakeholder_types", {"stakeholder_type": "Utility"})
		with self.assertRaises(frappe.ValidationError):
			live.save()

		draft = self.make_stakeholder(f"{self.prefix} Draft")
		draft.stakeholder_types = []
		draft.append("stakeholder_types", {"stakeholder_type": "Utility"})
		draft.save()
		self.assertFalse(draft.is_enterprise)

	def test_patch_gives_untyped_stakeholders_the_enterprise_type(self):
		stakeholder = self.make_stakeholder(self.prefix)
		frappe.db.delete("Stakeholder Type Detail", {"parent": stakeholder.name})
		give_untyped_stakeholders_the_enterprise_type()
		stakeholder.reload()
		self.assertEqual([row.stakeholder_type for row in stakeholder.stakeholder_types], ["Enterprise"])
