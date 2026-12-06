"""Migration safeguards for replacing Team Member with Employee."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4.migrate_team_members_to_employees import (
	EMPLOYEE_BY_TEAM_MEMBER,
	FIELDS,
	get_employee_matches,
	migrate_profile,
)


class TestMigrateTeamMembersToEmployees(FrappeTestCase):
	def test_legacy_controller_can_load_without_doctype_schema(self):
		from pathlib import Path

		from frappe.model.base_document import import_controller
		from frappe.model.document import Document
		from frappe.modules.utils import load_doctype_module

		module = load_doctype_module("Team Member", "Opero Site")
		self.assertTrue(issubclass(module.TeamMember, Document))
		self.assertFalse(Path(module.__file__).with_suffix(".json").exists())
		meta = SimpleNamespace(get_table_fields=lambda **kwargs: [])
		with (
			patch.object(
				frappe.db, "get_value", return_value=frappe._dict(module="Opero Site", custom=0, is_tree=0)
			),
			patch.object(frappe, "get_meta", return_value=meta),
		):
			self.assertIs(import_controller("Team Member"), module.TeamMember)

	@patch.dict(EMPLOYEE_BY_TEAM_MEMBER, {"Ada Ellis": "EMP-0002"})
	@patch("opero.patches.v0_4.migrate_team_members_to_employees.frappe.get_all")
	@patch("opero.patches.v0_4.migrate_team_members_to_employees.frappe.db.exists")
	def test_confirmed_employee_id_takes_precedence_over_name(self, exists, get_all):
		exists.return_value = True
		get_all.return_value = [SimpleNamespace(name="ada-ellis", member_name="Ada Ellis")]

		self.assertEqual(get_employee_matches(), [("ada-ellis", "EMP-0002")])
		get_all.assert_called_once_with("Team Member", fields=["name", "member_name"])

	@patch.dict(EMPLOYEE_BY_TEAM_MEMBER, {"Sam": "CON-0012"})
	@patch("opero.patches.v0_4.migrate_team_members_to_employees.frappe.get_all")
	@patch("opero.patches.v0_4.migrate_team_members_to_employees.frappe.db.exists")
	def test_preflight_rejects_missing_confirmed_employee_id(self, exists, get_all):
		exists.return_value = False
		get_all.return_value = [SimpleNamespace(name="sam", member_name="Sam")]

		with self.assertRaisesRegex(
			frappe.ValidationError, "mapped Employee 'CON-0012' for 'Sam' does not exist"
		):
			get_employee_matches()

	@patch("opero.patches.v0_4.migrate_team_members_to_employees.frappe.get_all")
	def test_preflight_rejects_missing_employee(self, get_all):
		get_all.side_effect = [[SimpleNamespace(name="TM-1", member_name="Missing Person")], []]
		with self.assertRaisesRegex(frappe.ValidationError, "no Employee matches 'Missing Person'"):
			get_employee_matches()

	@patch("opero.patches.v0_4.migrate_team_members_to_employees.frappe.get_all")
	def test_preflight_rejects_ambiguous_employee_name(self, get_all):
		get_all.side_effect = [
			[SimpleNamespace(name="TM-1", member_name="Shared Name")],
			["EMP-1", "EMP-2"],
		]
		with self.assertRaisesRegex(frappe.ValidationError, "multiple Employees are named 'Shared Name'"):
			get_employee_matches()

	@patch("opero.patches.v0_4.migrate_team_members_to_employees.frappe.get_doc")
	def test_profile_fields_move_without_changing_hr_status(self, get_doc):
		values = {field: f"value-{field}" for field in FIELDS}
		old = SimpleNamespace(status="Published", get=values.get)
		new = MagicMock(status="Active")
		get_doc.side_effect = [old, new]

		migrate_profile("TM-1", "EMP-1")

		for field, value in values.items():
			new.set.assert_any_call(field, value)
		self.assertEqual(new.website_status, "Published")
		self.assertEqual(new.status, "Active")
		self.assertEqual(new.use_alternative_image, 1)
		new.save.assert_called_once_with(ignore_permissions=True)
