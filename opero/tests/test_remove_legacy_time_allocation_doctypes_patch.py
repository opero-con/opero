from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4 import remove_legacy_time_allocation_doctypes
from opero.patches.v0_4.remove_legacy_time_allocation_doctypes import DOCTYPES, execute


class TestRemoveLegacyTimeAllocationDoctypes(FrappeTestCase):
	def test_tables_and_leftovers_are_removed(self):
		for doctype in DOCTYPES:
			frappe.db.sql_ddl(f"CREATE TABLE IF NOT EXISTS `tab{doctype}` (name varchar(140))")
		frappe.get_doc(
			doctype="Property Setter",
			name="Task Time Distribution-personnel-in_list_view",
			doc_type="Task Time Distribution",
			doctype_or_field="DocField",
			field_name="personnel",
			property="in_list_view",
			value="1",
		).db_insert()
		frappe.get_doc(
			doctype="DocType Link",
			parent="Project",
			parenttype="DocType",
			parentfield="links",
			link_doctype="Project Time Allocation",
			link_fieldname="project",
		).db_insert()

		execute()

		for doctype in DOCTYPES:
			self.assertFalse(frappe.db.table_exists(doctype))
			self.assertFalse(frappe.db.exists("DocType", doctype))
		self.assertFalse(frappe.db.exists("Property Setter", {"doc_type": "Task Time Distribution"}))
		self.assertFalse(frappe.db.exists("DocType Link", {"link_doctype": "Project Time Allocation"}))

	def test_running_twice_is_harmless(self):
		execute()
		execute()

	def test_uncopied_distributions_are_not_dropped(self):
		frappe.db.sql_ddl("CREATE TABLE IF NOT EXISTS `tabTask Time Distribution` (name varchar(140))")
		self.addCleanup(frappe.db.sql_ddl, "DROP TABLE IF EXISTS `tabTask Time Distribution`")
		frappe.db.sql("INSERT INTO `tabTask Time Distribution` (name) VALUES ('TTD-TEST-1')")

		with patch.object(remove_legacy_time_allocation_doctypes, "COPY_PATCH", "opero.patches.never_run"):
			with self.assertRaises(frappe.ValidationError):
				execute()
		self.assertTrue(frappe.db.table_exists("Task Time Distribution"))
