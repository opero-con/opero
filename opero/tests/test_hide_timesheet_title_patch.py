"""The Timesheet Title field stays off the form and the list."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4 import hide_timesheet_title


class TestHideTimesheetTitlePatch(FrappeTestCase):
	def test_hides_title_and_drops_it_from_list_columns(self):
		frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": "DocField",
				"doc_type": "Timesheet",
				"field_name": "title",
				"property": "in_list_view",
				"property_type": "Check",
				"value": "1",
			}
		).insert(ignore_if_duplicate=True)
		columns = [
			{"fieldname": "title", "label": "Title"},
			{"fieldname": "start_date", "label": "Start Date"},
		]
		if frappe.db.exists("List View Settings", "Timesheet"):
			frappe.db.set_value("List View Settings", "Timesheet", "fields", json.dumps(columns))
		else:
			frappe.get_doc(
				{"doctype": "List View Settings", "name": "Timesheet", "fields": json.dumps(columns)}
			).insert()

		hide_timesheet_title.execute()

		title = frappe.get_meta("Timesheet").get_field("title")
		self.assertTrue(title.hidden)
		self.assertFalse(title.in_list_view)
		fields = json.loads(frappe.db.get_value("List View Settings", "Timesheet", "fields"))
		self.assertEqual([column["fieldname"] for column in fields], ["start_date"])

	def test_leaves_list_view_settings_without_columns_alone(self):
		frappe.db.delete("List View Settings", {"name": "Timesheet"})
		hide_timesheet_title.execute()
		self.assertFalse(frappe.db.exists("List View Settings", "Timesheet"))
