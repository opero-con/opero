"""Personnel restricted to their own Employee can open records that name other people."""

from unittest.mock import patch

import frappe
from frappe.permissions import has_user_permission
from frappe.tests.utils import FrappeTestCase

OTHER_PERSON_LINKS = [
	("Timesheet", "custom_project_manager"),
	("Project", "custom_project_manager"),
	("Task Time Allocation", "personnel"),
]


def restricted_to(employee):
	permission = frappe._dict(doc=employee, applicable_for=None, is_default=0, hide_descendants=0)
	return patch(
		"frappe.core.doctype.user_permission.user_permission.get_user_permissions",
		return_value={"Employee": [permission]},
	)


class TestEmployeeRestrictedLinks(FrappeTestCase):
	def test_links_to_other_people_ignore_user_permissions(self):
		for doctype, fieldname in OTHER_PERSON_LINKS:
			with self.subTest(doctype=doctype, fieldname=fieldname):
				field = frappe.get_meta(doctype).get_field(fieldname)
				self.assertTrue(field.ignore_user_permissions)

	def test_own_timesheet_with_another_project_manager_is_readable(self):
		timesheet = frappe.get_doc(
			{"doctype": "Timesheet", "employee": "EMP-OWN", "custom_project_manager": "EMP-PM"}
		)
		with restricted_to("EMP-OWN"):
			self.assertTrue(has_user_permission(timesheet))

	def test_another_persons_timesheet_stays_restricted(self):
		timesheet = frappe.get_doc(
			{"doctype": "Timesheet", "employee": "EMP-OTHER", "custom_project_manager": "EMP-PM"}
		)
		with restricted_to("EMP-OWN"):
			self.assertFalse(has_user_permission(timesheet))

	def test_project_with_another_project_manager_is_readable(self):
		project = frappe.get_doc({"doctype": "Project", "custom_project_manager": "EMP-PM"})
		with restricted_to("EMP-OWN"):
			self.assertTrue(has_user_permission(project))

	def test_task_budgeted_for_colleagues_is_readable(self):
		task = frappe.get_doc(
			{
				"doctype": "Task",
				"custom_time_allocation": [
					{"personnel": "EMP-OWN", "hours": 10},
					{"personnel": "EMP-COLLEAGUE", "hours": 20},
				],
			}
		)
		with restricted_to("EMP-OWN"):
			self.assertTrue(has_user_permission(task))
