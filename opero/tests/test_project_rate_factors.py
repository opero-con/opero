"""The project owns its rate factor, and timesheet rows are costed by it."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.events import timesheet as timesheet_events
from opero.events.project import ensure_rate_factor, get_rate_factor


class TestProjectRateFactors(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = frappe.db.get_value("Company", {}, "name")
		cls.costed = cls._project("Rate Factor Costed", track_costs=1)
		cls.uncosted = cls._project("Rate Factor Uncosted", track_costs=0)

	@classmethod
	def _project(cls, project_name, track_costs):
		project = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": project_name,
				"company": cls.company,
				"custom_track_costs": track_costs,
			}
		)
		project.flags.ignore_mandatory = True
		return project.insert(ignore_permissions=True).name

	def test_project_that_tracks_costs_gets_its_rate_factor(self):
		self.assertEqual(get_rate_factor(self.costed), f"{self.costed} Rate Factor")
		self.assertEqual(
			frappe.db.get_value("Activity Type", f"{self.costed} Rate Factor", "activity_type"),
			"Rate Factor Costed",
		)

	def test_project_without_costs_has_no_rate_factor(self):
		self.assertIsNone(get_rate_factor(self.uncosted))
		self.assertFalse(frappe.db.exists("Activity Type", {"custom_project": self.uncosted}))

	def test_rate_name_taken_by_another_project_gets_the_project_id(self):
		project = frappe.get_doc("Project", self.uncosted)
		project.project_name = "Rate Factor Costed"
		self.assertEqual(
			frappe.db.get_value("Activity Type", ensure_rate_factor(project), "activity_type"),
			f"Rate Factor Costed ({self.uncosted})",
		)

	def _timesheet(self, *rows):
		return frappe.get_doc(
			{
				"doctype": "Timesheet",
				"parent_project": self.costed,
				"employee_name": "Rate Person",
				"time_logs": list(rows),
			}
		)

	def test_rows_take_their_project_rate_factor_and_drop_old_rates(self):
		timesheet = self._timesheet(
			{"activity_type": "Elsewhere", "costing_rate": 50, "billing_rate": 90},
			{"project": self.uncosted, "activity_type": "Elsewhere", "costing_rate": 50},
		)
		timesheet_events.set_rate_factors(timesheet)
		first, second = timesheet.time_logs
		self.assertEqual(
			(first.activity_type, first.costing_rate, first.billing_rate),
			(f"{self.costed} Rate Factor", 0, 0),
		)
		self.assertEqual((second.activity_type, second.costing_rate), (None, 0))

	def test_unchanged_rate_factor_keeps_its_rates(self):
		timesheet = self._timesheet({"activity_type": f"{self.costed} Rate Factor", "costing_rate": 50})
		timesheet_events.set_rate_factors(timesheet)
		self.assertEqual(timesheet.time_logs[0].costing_rate, 50)

	def test_submit_warns_about_rows_costed_at_zero(self):
		timesheet = self._timesheet(
			{"activity_type": f"{self.costed} Rate Factor"}, {"project": self.uncosted}
		)
		with patch.object(timesheet_events.frappe, "msgprint") as msgprint:
			timesheet_events._warn_missing_personnel_rates(timesheet)
		self.assertIn(self.costed, msgprint.call_args.args[0])
		self.assertNotIn(self.uncosted, msgprint.call_args.args[0])

	def test_submit_is_quiet_when_rows_have_rates(self):
		timesheet = self._timesheet({"activity_type": f"{self.costed} Rate Factor", "costing_rate": 50})
		with patch.object(timesheet_events.frappe, "msgprint") as msgprint:
			timesheet_events._warn_missing_personnel_rates(timesheet)
		msgprint.assert_not_called()

	def test_timesheets_have_no_rate_factor_picker(self):
		self.assertFalse(frappe.get_meta("Timesheet").has_field("custom_pb_rate"))
		self.assertEqual(frappe.get_meta("Timesheet Detail").get_field("activity_type").read_only, 1)
		self.assertEqual(frappe.get_meta("Project").get_field("custom_track_costs").default, "1")
