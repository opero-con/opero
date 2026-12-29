import frappe
from frappe.permissions import setup_custom_perms
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4 import let_consultants_read_their_task_orders as patch

DOCTYPE = "Consultant Task Order"


class TestConsultantTaskOrderAccess(FrappeTestCase):
	def setUp(self):
		setup_custom_perms(DOCTYPE)
		frappe.db.delete("Custom DocPerm", {"parent": DOCTYPE, "role": "Employee"})
		self.rule = frappe.get_doc(
			doctype="Custom DocPerm",
			parent=DOCTYPE,
			role="Employee",
			permlevel=0,
			if_owner=1,
			select=1,
			read=1,
		).insert(ignore_permissions=True)
		frappe.clear_cache(doctype=DOCTYPE)
		self.addCleanup(frappe.clear_cache, doctype=DOCTYPE)
		self.addCleanup(frappe.set_user, "Administrator")

		self.consultant, self.user = self._consultant()
		other, _user = self._consultant()
		self.own_order = self._record(DOCTYPE, personnel=self.consultant)
		self.other_order = self._record(DOCTYPE, personnel=other)

	def _record(self, doctype, **values):
		doc = frappe.get_doc(
			dict(doctype=doctype, name="cto-access-" + frappe.generate_hash(length=10), **values)
		)
		doc.db_insert()
		return doc.name

	def _consultant(self):
		email = f"consultant-{frappe.generate_hash(length=8)}@example.com"
		user = frappe.get_doc(
			doctype="User", email=email, first_name="Consultant", send_welcome_email=0
		).insert(ignore_permissions=True)
		employee = self._record("Employee", employee_name="Consultant", user_id=email, status="Active")
		user.add_roles("Employee")
		frappe.get_doc(
			doctype="User Permission",
			user=email,
			allow="Employee",
			for_value=employee,
			apply_to_all_doctypes=0,
			applicable_for=DOCTYPE,
		).insert(ignore_permissions=True)
		return employee, email

	def _can(self, ptype, order):
		return bool(frappe.has_permission(DOCTYPE, ptype, doc=order, user=self.user))

	def test_consultant_reads_only_their_own_orders(self):
		self.assertFalse(self._can("read", self.own_order))

		patch.execute()

		self.assertTrue(self._can("read", self.own_order))
		self.assertFalse(self._can("write", self.own_order))
		self.assertFalse(self._can("read", self.other_order))
		frappe.set_user(self.user)
		self.assertEqual(frappe.get_list(DOCTYPE, pluck="name"), [self.own_order])

	def test_patch_can_run_twice(self):
		patch.execute()
		patch.execute()
		rules = frappe.get_all(
			"Custom DocPerm", {"parent": DOCTYPE, "role": "Employee"}, ["name", "if_owner"]
		)
		self.assertEqual(rules, [{"name": self.rule.name, "if_owner": 0}])

	def test_rule_with_write_is_left_alone(self):
		self.rule.db_set("write", 1)
		patch.execute()
		self.assertEqual(frappe.db.get_value("Custom DocPerm", self.rule.name, "if_owner"), 1)
