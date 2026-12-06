"""Every project owns its rate factor; Track costs decides whether missing personnel rates warn."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.events import timesheet as timesheet_events
from opero.events.project import get_rate_factor


class TestProjectRateFactors(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = frappe.db.get_value("Company", {}, "name")
		cls.costed = cls._project("Rate Factor Costed", track_costs=1)

	@classmethod
	def _project(cls, project_name, track_costs=0):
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

	def test_project_that_tracks_costs_gets_its_rate_factor_on_save(self):
		self.assertEqual(
			frappe.db.get_value("Activity Type", {"custom_project": self.costed}, ["name", "activity_type"]),
			(f"{self.costed} Rate Factor", "Rate Factor Costed"),
		)

	def test_project_without_costs_gets_its_rate_factor_when_first_needed(self):
		project = self._project("Rate Factor Later")
		self.assertFalse(frappe.db.exists("Activity Type", {"custom_project": project}))
		self.assertEqual(get_rate_factor(project), f"{project} Rate Factor")

	def test_rate_name_already_taken_gets_the_project_id(self):
		frappe.get_doc({"doctype": "Activity Type", "activity_type": "Rate Factor Clash"}).db_insert()
		project = self._project("Rate Factor Clash")
		self.assertEqual(
			frappe.db.get_value("Activity Type", get_rate_factor(project), "activity_type"),
			f"Rate Factor Clash ({project})",
		)

	def _timesheet(self, *rows):
		return frappe.get_doc(
			{
				"doctype": "Timesheet",
				"parent_project": self.costed,
				"employee": "EMP-RATE",
				"employee_name": "Rate Person",
				"time_logs": list(rows),
			}
		)

	def test_rows_take_their_project_rate_factor_and_drop_old_rates(self):
		uncosted = self._project("Rate Factor Rows")
		timesheet = self._timesheet(
			{"activity_type": "Elsewhere", "costing_rate": 50, "billing_rate": 90},
			{"project": uncosted, "activity_type": "Elsewhere", "costing_rate": 50},
		)
		timesheet_events.set_rate_factors(timesheet)
		first, second = timesheet.time_logs
		self.assertEqual(
			(first.activity_type, first.costing_rate, first.billing_rate),
			(f"{self.costed} Rate Factor", 0, 0),
		)
		self.assertEqual((second.activity_type, second.costing_rate), (f"{uncosted} Rate Factor", 0))

	def test_unchanged_rate_factor_keeps_its_rates(self):
		timesheet = self._timesheet({"activity_type": f"{self.costed} Rate Factor", "costing_rate": 50})
		timesheet_events.set_rate_factors(timesheet)
		self.assertEqual(timesheet.time_logs[0].costing_rate, 50)

	def test_uncosted_project_rows_pass_the_erpnext_submit_check(self):
		uncosted = self._project("Rate Factor Submit")
		timesheet = self._timesheet(
			{
				"project": uncosted,
				"from_time": "2026-12-01 09:00:00",
				"to_time": "2026-12-01 11:00:00",
				"hours": 2,
			}
		)
		timesheet_events.set_rate_factors(timesheet)
		timesheet.validate_mandatory_fields()

	def test_submit_warns_only_for_projects_that_track_costs(self):
		uncosted = self._project("Rate Factor Quiet")
		timesheet = self._timesheet({}, {"project": uncosted})
		timesheet_events.set_rate_factors(timesheet)
		with patch.object(timesheet_events.frappe, "msgprint") as msgprint:
			timesheet_events._warn_missing_personnel_rates(timesheet)
		self.assertIn(self.costed, msgprint.call_args.args[0])
		self.assertNotIn(uncosted, msgprint.call_args.args[0])

	def test_submit_is_quiet_when_rows_have_rates(self):
		timesheet = self._timesheet({"activity_type": f"{self.costed} Rate Factor", "costing_rate": 50})
		with patch.object(timesheet_events.frappe, "msgprint") as msgprint:
			timesheet_events._warn_missing_personnel_rates(timesheet)
		msgprint.assert_not_called()

	def test_timesheets_have_no_rate_factor_picker(self):
		self.assertFalse(frappe.get_meta("Timesheet").has_field("custom_pb_rate"))
		self.assertEqual(frappe.get_meta("Timesheet Detail").get_field("activity_type").read_only, 1)
		self.assertEqual(frappe.get_meta("Project").get_field("custom_track_costs").default, "1")
