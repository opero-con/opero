import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4.drop_wash_personnel import DOCTYPES, execute


def delete_committed(records):
	for doctype, name in records:
		frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
	frappe.db.commit()


class TestDropWashPersonnel(FrappeTestCase):
	def test_doctypes_tables_and_stale_contact_links_are_removed(self):
		for doctype in DOCTYPES:
			frappe.db.sql_ddl(f"CREATE TABLE IF NOT EXISTS `tab{doctype}` (name varchar(140))")
		stakeholder = frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_name": "Roster Link Test " + frappe.generate_hash(length=6),
				"stakeholder_roles": [{"stakeholder_role": "Enterprise"}],
			}
		).insert(ignore_permissions=True)
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Roster Link Test",
				"links": [{"link_doctype": "Stakeholder", "link_name": stakeholder.name}],
			}
		).insert(ignore_permissions=True)
		# The patch's DROP TABLE commits these, so the test rollback cannot remove them.
		self.addCleanup(delete_committed, [("Contact", contact.name), ("Stakeholder", stakeholder.name)])
		frappe.get_doc(
			doctype="Dynamic Link",
			parent=contact.name,
			parenttype="Contact",
			parentfield="links",
			link_doctype="WaSH Personnel",
			link_name="Old roster entry",
			idx=2,
		).db_insert()

		execute()

		for doctype in DOCTYPES:
			self.assertFalse(frappe.db.table_exists(doctype))
			self.assertFalse(frappe.db.exists("DocType", doctype))
		links = frappe.get_all("Dynamic Link", filters={"parent": contact.name}, pluck="link_doctype")
		self.assertEqual(links, ["Stakeholder"])

	def test_a_roster_with_records_is_not_dropped(self):
		frappe.db.sql_ddl("CREATE TABLE IF NOT EXISTS `tabWASH Personnel` (name varchar(140))")
		self.addCleanup(frappe.db.sql_ddl, "DROP TABLE IF EXISTS `tabWASH Personnel`")
		frappe.db.sql("INSERT INTO `tabWASH Personnel` (name) VALUES ('WP-TEST-1')")
		with self.assertRaises(frappe.ValidationError):
			execute()
		self.assertTrue(frappe.db.table_exists("WASH Personnel"))

	def test_running_twice_is_harmless(self):
		execute()
		execute()
