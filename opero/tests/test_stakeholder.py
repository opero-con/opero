import frappe
from frappe.desk.search import search_link
from frappe.tests.utils import FrappeTestCase

from opero.opero.doctype.stakeholder.stakeholder import get_stakeholder_primary
from opero.opero_site.publish import content_path_for, pending_from_status
from opero.patches.v0_4.move_partners_into_stakeholders import move_partner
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

	def test_a_trailing_limited_is_shortened_to_ltd_keeping_capitals(self):
		mixed = self.make_stakeholder(self.prefix + " Example Water Company Limited", ("Utility",))
		upper = self.make_stakeholder(self.prefix + " EXAMPLE PUMPS LIMITED (EP)", ("Utility",))
		self.assertEqual(mixed.stakeholder_name, self.prefix + " Example Water Company Ltd")
		self.assertEqual(upper.stakeholder_name, self.prefix + " EXAMPLE PUMPS LTD (EP)")
		for name in (" Unlimited Water", " Limited Access Water Project", " Example Pumps Ltd"):
			kept = self.make_stakeholder(self.prefix + name, ("Utility",))
			self.assertEqual(kept.stakeholder_name, self.prefix + name)

	def test_link_search_finds_a_stakeholder_by_short_name(self):
		doc = self.make_stakeholder(self.prefix + " Valley Water", ("Utility",), short_name="EXVAWASCO")
		results = search_link("Stakeholder", "EXVAWASCO")
		match = next(result for result in results if result["value"] == doc.name)
		self.assertIn("EXVAWASCO", match["description"])

	def test_logo_is_the_native_form_image(self):
		meta = frappe.get_meta("Stakeholder")
		self.assertEqual(meta.image_field, "logo")
		self.assertEqual(meta.get_field(meta.image_field).fieldtype, "Attach Image")
		self.assertFalse(meta.has_field("image"))
		stakeholder = self.make_stakeholder(
			"Logo Profile Test", status="Onboarded", logo="/files/stakeholder-logo.png"
		)
		stakeholder.reload()
		listing = stakeholder.get_listing("Enterprises")
		self.assertEqual(stakeholder.get(meta.image_field), listing.to_site_frontmatter()["logo"])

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

	def publish(self, stakeholder, section):
		stakeholder.get_listing(section).show_on_website = 1
		stakeholder.save()
		return stakeholder.get_listing(section)

	def test_names_colliding_with_a_website_slug_are_rejected_within_a_section(self):
		self.make_stakeholder(f"{self.prefix} Acme")
		with self.assertRaises(frappe.ValidationError):
			self.make_stakeholder(f"{self.prefix}, Acme!")
		partner = self.make_stakeholder(f"{self.prefix}, Acme!", types=("Partner",))
		self.assertEqual([row.section for row in partner.website_listings], ["Partners"])

	def test_other_types_share_names_and_never_reach_the_website(self):
		self.make_stakeholder(f"{self.prefix} Acme")
		utility = self.make_stakeholder(f"{self.prefix}, Acme!", types=("Utility",), status="Onboarded")
		self.assertEqual(utility.website_listings, [])
		self.assertFalse(utility.status)

	def test_each_section_publishes_on_its_own(self):
		both = self.make_stakeholder(
			self.prefix, types=("Enterprise", "Partner", "Utility"), website="https://acme.example"
		)
		self.assertEqual([row.section for row in both.website_listings], ["Enterprises", "Partners"])
		partners = self.publish(both, "Partners")
		enterprises = both.get_listing("Enterprises")
		self.assertEqual((partners.website_status, enterprises.website_status), ("To publish", "Draft"))
		self.assertTrue(content_path_for(partners).startswith("content/partners/"))
		self.assertTrue(content_path_for(enterprises).startswith("content/enterprises/"))
		pending = pending_from_status()
		self.assertIn({"path": content_path_for(partners), "action": "update"}, pending)
		self.assertNotIn(content_path_for(enterprises), [row["path"] for row in pending])
		self.assertEqual(partners.to_site_frontmatter()["url"], "https://acme.example")
		self.assertNotIn("url", enterprises.to_site_frontmatter())

	def test_a_type_with_a_live_listing_stays_until_unpublished(self):
		live = self.make_stakeholder(self.prefix, types=("Enterprise", "Partner"))
		self.publish(live, "Partners").db_set("website_status", "Published")
		live.reload()
		live.stakeholder_types = [row for row in live.stakeholder_types if row.stakeholder_type != "Partner"]
		with self.assertRaises(frappe.ValidationError):
			live.save()

		draft = self.make_stakeholder(f"{self.prefix} Draft", types=("Enterprise", "Partner"))
		draft.stakeholder_types = [
			row for row in draft.stakeholder_types if row.stakeholder_type != "Partner"
		]
		draft.save()
		self.assertEqual([row.section for row in draft.website_listings], ["Enterprises"])

	def test_patch_moves_a_partner_into_a_new_stakeholder_keeping_its_id(self):
		partner = frappe._dict(
			name="P99991",
			partner_name=f"{self.prefix} Trust",
			url="https://trust.example",
			logo="/files/trust.png",
			show_on_website=1,
			website_status="Published",
			sort_order=3,
		)
		move_partner(partner)
		moved = frappe.get_doc("Stakeholder", "P99991")
		self.assertEqual((moved.website, moved.logo), ("https://trust.example", "/files/trust.png"))
		listing = moved.get_listing("Partners")
		self.assertEqual((listing.website_status, listing.sort_order), ("Published", 3))
		self.assertNotIn(content_path_for(listing), [row["path"] for row in pending_from_status()])

	def test_patch_merges_a_partner_into_the_stakeholder_with_its_slug(self):
		enterprise = self.make_stakeholder(f"{self.prefix} Acme", website="https://acme.example")
		partner = frappe._dict(
			name="P99992",
			partner_name=f"{self.prefix}, ACME!",
			url="https://other.example",
			logo="/files/acme-partner.png",
			show_on_website=0,
			website_status="Draft",
			sort_order=10,
		)
		move_partner(partner)
		enterprise.reload()
		self.assertFalse(frappe.db.exists("Stakeholder", "P99992"))
		self.assertEqual(
			sorted(row.stakeholder_type for row in enterprise.stakeholder_types), ["Enterprise", "Partner"]
		)
		self.assertEqual(
			(enterprise.website, enterprise.logo), ("https://acme.example", "/files/acme-partner.png")
		)
		self.assertEqual(enterprise.get_listing("Partners").website_status, "Draft")

	def test_patch_keeps_one_listing_for_duplicate_partners(self):
		fields = {
			"partner_name": f"{self.prefix} Twin",
			"url": "https://twin.example",
			"logo": "/media/partners/twin.png",
			"show_on_website": 1,
			"website_status": "Published",
			"sort_order": 0,
		}
		move_partner(frappe._dict(name="P99993", **fields))
		move_partner(frappe._dict(name="P99994", **fields))
		moved = frappe.get_doc("Stakeholder", "P99993")
		self.assertFalse(frappe.db.exists("Stakeholder", "P99994"))
		self.assertEqual([row.section for row in moved.website_listings], ["Partners"])

	def test_patch_gives_untyped_stakeholders_the_enterprise_type(self):
		stakeholder = self.make_stakeholder(self.prefix)
		frappe.db.delete("Stakeholder Type Detail", {"parent": stakeholder.name})
		give_untyped_stakeholders_the_enterprise_type()
		stakeholder.reload()
		self.assertEqual([row.stakeholder_type for row in stakeholder.stakeholder_types], ["Enterprise"])
