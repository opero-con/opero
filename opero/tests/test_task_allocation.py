"""Task Allocation submission, derived totals, capacity, the Task grid, and the Task Time Distribution copy."""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from opero.events import task as task_events
from opero.events.project import get_budget_unit
from opero.opero.doctype.task_allocation import task_allocation
from opero.patches.v0_4 import copy_task_time_distribution_to_task_allocation as copy_patch
from opero.patches.v0_4 import set_task_budgets_from_allocations as budget_patch


class TestTaskBudget(FrappeTestCase):
	def setUp(self):
		self.previous_user = frappe.session.user
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, self.previous_user)
		suffix = frappe.generate_hash(length=12)
		self.employee = self._record("Employee", first_name="Budget test", employee_name="Budget test")
		self.project = self._record("Project", project_name="Budget test " + suffix)
		self.task = self._record("Task", subject="Budget test", project=self.project)

	def _record(self, doctype, **values):
		doc = frappe.get_doc(
			dict(doctype=doctype, name="budget-test-" + frappe.generate_hash(length=12), **values)
		)
		doc.db_insert()
		return doc.name

	def _budget(self, hours, employee=None):
		return self._record(
			"Task Time Allocation",
			parent=self.task,
			parenttype="Task",
			parentfield="custom_budget",
			personnel=employee or self.employee,
			hours=hours,
		)

	def _submit(self, hours, month="Feb"):
		doc = frappe.get_doc(
			dict(
				doctype="Task Allocation",
				task=self.task,
				employee=self.employee,
				month=month,
				year="2026",
				hours=hours,
			)
		).insert()
		doc.submit()
		return doc

	def _save_task(self, edit):
		task = frappe.get_doc("Task", self.task)
		task._doc_before_save = frappe.get_doc("Task", self.task)
		edit(task)
		task_events.validate_task(task)
		return task

	def _row(self):
		budget = task_allocation.get_budget(self.task, self.employee)
		return (budget.hours, flt(budget.committed), budget.overrun) if budget else None

	def test_allocation_within_budget_has_no_overrun(self):
		self._budget(20)
		self._submit(12)
		self.assertEqual(self._row(), (20, 12, 0))

	def test_allocation_past_the_budget_is_refused(self):
		self._budget(20)
		self._submit(12)
		with self.assertRaisesRegex(frappe.ValidationError, "so 8h is left"):
			self._submit(10, month="Mar")
		self.assertEqual(self._row(), (20, 12, 0))

	def test_allocation_up_to_the_budget_submits(self):
		self._budget(20)
		self._submit(12)
		self._submit(8, month="Mar")
		self.assertEqual(self._row(), (20, 20, 0))

	def _lower_budget(self, hours):
		frappe.db.set_value("Task Time Allocation", {"parent": self.task}, "hours", hours)
		task_allocation.update_budget_usage(self.task, self.employee)

	def _amend(self, allocation, hours):
		allocation.reload()
		allocation.cancel()
		amended = frappe.copy_doc(allocation)
		amended.update({"amended_from": allocation.name, "hours": hours, "docstatus": 0})
		amended.insert()
		amended.submit()
		return amended

	def test_amendment_can_reduce_an_existing_overrun(self):
		self._budget(20)
		allocation = self._submit(12)
		self._lower_budget(10)
		self._amend(allocation, 11)
		self.assertEqual(self._row(), (10, 11, 1))

	def test_amendment_cannot_grow_an_existing_overrun(self):
		self._budget(20)
		allocation = self._submit(12)
		self._lower_budget(10)
		with self.assertRaisesRegex(frappe.ValidationError, "so 10h is left"):
			self._amend(allocation, 13)

	def test_submit_without_budget_row_is_refused(self):
		draft = frappe.get_doc(
			dict(
				doctype="Task Allocation",
				task=self.task,
				employee=self.employee,
				month="Feb",
				year="2026",
				hours=8,
			)
		).insert()
		with self.assertRaises(frappe.ValidationError):
			draft.submit()
		self.assertIsNone(self._row())

	def test_zero_budget_row_refuses_allocations(self):
		self._budget(0)
		with self.assertRaises(frappe.ValidationError):
			self._submit(8)

	def test_cancelling_clears_the_overrun(self):
		self._budget(20)
		allocation = self._submit(12)
		self._lower_budget(10)
		allocation.cancel()
		self.assertEqual(self._row(), (10, 0, 0))

	def test_task_budget_edits_recalculate_the_overrun(self):
		self._budget(20)
		self._submit(12)

		def set_budget(hours):
			return lambda task: setattr(task.custom_budget[0], "hours", hours)

		lowered = self._save_task(set_budget(10))
		self.assertEqual(lowered.custom_budget[0].overrun, 2)
		raised = self._save_task(set_budget(30))
		row = raised.custom_budget[0]
		self.assertEqual((row.committed, row.overrun), (12, 0))

	def test_rows_of_people_with_allocations_cannot_be_removed(self):
		self._budget(20)
		self._submit(12)
		with self.assertRaises(frappe.ValidationError):
			self._save_task(lambda task: task.set("custom_budget", []))

	def test_budget_rows_are_edited_in_the_time_budget_table(self):
		field = frappe.get_meta("Task").get_field("custom_budget")
		self.assertEqual(
			(field.label, field.options, field.hidden), ("Time Budget", "Task Time Allocation", 1)
		)

	def test_task_keeps_one_allocated_total(self):
		meta = frappe.get_meta("Task")
		self.assertEqual(meta.get_field("custom_total_allocated").label, "Total Allocated")
		self.assertIsNone(meta.get_field("custom_total_days"))
		self.assertIsNone(meta.get_field("custom_total_hours"))

	def test_task_expected_dates_keep_only_the_day(self):
		def set_dates(task):
			task.exp_start_date = "2026-11-01 12:24:54"
			task.exp_end_date = "2027-01-31 09:17:49"

		task = self._save_task(set_dates)
		self.assertEqual(
			(str(task.exp_start_date), str(task.exp_end_date)),
			("2026-11-01 00:00:00", "2027-01-31 00:00:00"),
		)

	def test_task_save_keeps_budget_days_in_step_with_hours(self):
		standard_hours = frappe.db.get_single_value("HR Settings", "standard_working_hours")
		frappe.db.set_single_value("HR Settings", "standard_working_hours", 7)
		self.addCleanup(frappe.db.set_single_value, "HR Settings", "standard_working_hours", standard_hours)
		self._budget(21)
		task = self._save_task(lambda task: None)
		self.assertEqual(task.custom_budget[0].days, 3)

	def test_budget_unit_comes_from_the_project(self):
		standard_hours = frappe.db.get_single_value("HR Settings", "standard_working_hours")
		frappe.db.set_single_value("HR Settings", "standard_working_hours", 7)
		self.addCleanup(frappe.db.set_single_value, "HR Settings", "standard_working_hours", standard_hours)
		frappe.db.set_value("Project", self.project, "custom_budget_unit", "Days")
		self.assertEqual(get_budget_unit(self.project), {"unit": "Days", "hours_per_day": 7})

	def test_budget_unit_defaults_to_hours_at_the_standard_day(self):
		standard_hours = frappe.db.get_single_value("HR Settings", "standard_working_hours")
		frappe.db.set_single_value("HR Settings", "standard_working_hours", 7)
		self.addCleanup(frappe.db.set_single_value, "HR Settings", "standard_working_hours", standard_hours)
		self.assertEqual(get_budget_unit(self.project), {"unit": "Hours", "hours_per_day": 7})
		self.assertEqual(get_budget_unit(None), {"unit": "Hours", "hours_per_day": 7})

	def test_spread_hours_rounds_to_half_hours(self):
		self.assertEqual(task_allocation.spread_hours(10, [1, 1, 1]), [3.5, 3.5, 3.0])
		self.assertEqual(task_allocation.spread_hours(9, [140, 70]), [6.0, 3.0])

	def _date_task(self):
		frappe.db.set_value("Task", self.task, {"exp_start_date": "2026-01-15", "exp_end_date": "2026-03-10"})

	def _distribution(self, today="2026-01-10", include_past=False):
		with patch.object(task_allocation, "today", return_value=today):
			return task_allocation.get_distribution(self.task, self.employee, include_past=include_past)

	def test_distribution_fills_only_months_with_nothing_submitted(self):
		self._date_task()
		self._budget(20)
		self._submit(2, month="Jan")
		frappe.get_doc(
			dict(
				doctype="Task Allocation",
				task=self.task,
				employee=self.employee,
				month="Mar",
				year="2026",
				hours=3,
			)
		).insert()
		plan = self._distribution()
		self.assertEqual((plan["remaining"], plan["evenly"]), (18, True))
		self.assertEqual([(draft.month, draft.hours) for draft in plan["drafts"]], [("Mar", 3.0)])
		self.assertEqual(
			[(row["month"], row["allocated"], row["hours"]) for row in plan["months"]],
			[("Jan", 2.0, 0), ("Feb", 0, 9.0), ("Mar", 0, 9.0)],
		)

	def test_distribution_skips_past_months(self):
		self._date_task()
		self._budget(10)
		plan = self._distribution(today="2026-02-20")
		self.assertEqual(
			[(row["month"], row["hours"]) for row in plan["months"]], [("Feb", 5.0), ("Mar", 5.0)]
		)

	def test_distribution_can_include_past_months(self):
		self._date_task()
		self._budget(12)
		self._submit(3, month="Feb")
		plan = self._distribution(today="2026-03-05", include_past=True)
		self.assertEqual(
			[(row["month"], row["allocated"], row["hours"]) for row in plan["months"]],
			[("Jan", 0, 4.5), ("Feb", 3.0, 0), ("Mar", 0, 4.5)],
		)

	def test_distribution_leaves_top_ups_to_the_pm_when_every_month_has_hours(self):
		self._date_task()
		self._budget(20)
		for month in ("Jan", "Feb", "Mar"):
			self._submit(2, month=month)
		plan = self._distribution()
		self.assertEqual(plan["remaining"], 14)
		self.assertEqual([row["hours"] for row in plan["months"]], [0, 0, 0])

	def test_distribution_after_the_task_offers_only_past_months(self):
		self._date_task()
		self._budget(10)
		self.assertEqual(self._distribution(today="2026-04-01")["months"], [])
		self.assertEqual(len(self._distribution(today="2026-04-01", include_past=True)["months"]), 3)

	def test_distribution_weights_months_by_working_time(self):
		self._date_task()
		self._budget(21)
		with patch.object(task_allocation, "get_available_hours", side_effect=[140, 70, 70]):
			plan = self._distribution()
		self.assertFalse(plan["evenly"])
		self.assertEqual([row["hours"] for row in plan["months"]], [10.5, 5.0, 5.5])

	def test_distribution_needs_a_budget_row(self):
		self._date_task()
		with self.assertRaises(frappe.ValidationError):
			self._distribution()

	def test_distribution_refuses_when_nothing_is_left(self):
		self._date_task()
		self._budget(5)
		self._submit(5)
		with self.assertRaises(frappe.ValidationError):
			self._distribution()

	def test_create_distribution_makes_drafts_for_months_with_hours(self):
		self._budget(20)
		names = task_allocation.create_distribution(
			self.task,
			self.employee,
			[{"month": "Jan", "year": "2026", "hours": 4}, {"month": "Feb", "year": 2026, "hours": 0}],
		)
		self.assertEqual(len(names), 1)
		self.assertEqual(frappe.db.get_value("Task Allocation", names[0], ["docstatus", "hours"]), (0, 4))

	def test_create_distribution_can_submit_the_allocations(self):
		self._budget(20)
		names = task_allocation.create_distribution(
			self.task, self.employee, [{"month": "Mar", "year": "2026", "hours": 6}], submit=True
		)
		self.assertEqual(frappe.db.get_value("Task Allocation", names[0], ["docstatus", "hours"]), (1, 6))

	def test_create_distribution_refuses_more_than_is_left(self):
		self._budget(10)
		self._submit(4)
		with self.assertRaisesRegex(frappe.ValidationError, "add up to 7h, but only 6h"):
			task_allocation.create_distribution(
				self.task, self.employee, [{"month": "Mar", "year": "2026", "hours": 7}]
			)

	def test_one_budget_row_per_person(self):
		self._budget(20)

		def duplicate(task):
			task.append("custom_budget", {"personnel": self.employee, "hours": 5})

		with self.assertRaises(frappe.ValidationError):
			self._save_task(duplicate)

	def test_patch_merges_duplicates_and_records_overruns(self):
		self._budget(1)
		allocation = self._submit(1)
		frappe.db.delete("Task Time Allocation", {"parent": self.task})
		self._budget(3)
		self._budget(4)
		other = self._record("Employee", first_name="Budget other", employee_name="Budget other")
		frappe.db.set_value("Task Allocation", allocation.name, {"employee": other, "hours": 9})
		with patch.object(budget_patch, "show_hours_budget"):
			budget_patch.execute()
		self.assertEqual(self._row(), (7, 0, 0))
		added = task_allocation.get_budget(self.task, other)
		self.assertEqual((added.hours, added.committed, added.overrun), (0, 9, 9))


class TestTaskAllocation(FrappeTestCase):
	def setUp(self):
		self.previous_user = frappe.session.user
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, self.previous_user)
		self.employee = self._record(
			"Employee", first_name="Allocation test", employee_name="Allocation test"
		)
		self.project = self._record(
			"Project", project_name="Allocation test " + frappe.generate_hash(length=12)
		)
		self.task = self._record(
			"Task",
			subject="Allocation test",
			project=self.project,
			exp_start_date="2026-01-15",
			exp_end_date="2026-03-10",
		)
		self._budget(self.task)

	def _record(self, doctype, **values):
		doc = frappe.get_doc(
			dict(doctype=doctype, name="alloc-test-" + frappe.generate_hash(length=12), **values)
		)
		doc.db_insert()
		return doc.name

	def _budget(self, task):
		self._record(
			"Task Time Allocation",
			parent=task,
			parenttype="Task",
			parentfield="custom_budget",
			personnel=self.employee,
			hours=1000,
		)

	def _allocate(self, day, hours, submit=True, task=None):
		month = task_allocation.get_month_fields(day)
		doc = frappe.get_doc(
			dict(
				doctype="Task Allocation",
				task=task or self.task,
				employee=self.employee,
				month=month["month"],
				year=month["year"],
				hours=hours,
			)
		).insert()
		if submit:
			doc.submit()
		return doc

	def _submit_timesheet(self, day, hours):
		sheet = self._record("Timesheet", employee=self.employee, parent_project=self.project, docstatus=1)
		self._record(
			"Timesheet Detail",
			parent=sheet,
			parenttype="Timesheet",
			parentfield="time_logs",
			task=self.task,
			from_time=f"{day} 09:00:00",
			hours=hours,
		)

	def _totals(self):
		return (
			frappe.db.get_value("Task", self.task, "custom_total_allocated"),
			frappe.db.get_value("Project", self.project, "custom_allocated_hours"),
		)

	def test_month_start_and_project_are_derived(self):
		doc = self._allocate("2026-02-17", 8)
		self.assertEqual((doc.month, doc.year, str(doc.month_start)), ("Feb", "2026", "2026-02-01"))
		self.assertEqual(doc.project, self.project)

	def test_name_is_prefix_creation_month_and_counter_without_entity(self):
		company = frappe.db.get_value("Company", {}, "name")
		frappe.db.set_value("Project", self.project, "company", company)
		self.assertRegex(
			self._allocate("2026-12-01", 1).name, rf"^TAL{frappe.utils.nowdate()[2:4]}\d{{2}}[1-9]\d*$"
		)

	def test_year_must_be_four_digits(self):
		doc = frappe.get_doc(
			dict(
				doctype="Task Allocation",
				task=self.task,
				employee=self.employee,
				month="Feb",
				year="26",
				hours=1,
			)
		)
		with self.assertRaises(frappe.ValidationError):
			doc.insert()

	def test_only_submitted_allocations_count(self):
		draft = self._allocate("2026-01-01", 10, submit=False)
		self.assertEqual(self._totals(), (0, 0))
		draft.submit()
		self._allocate("2026-02-01", 5.5)
		self.assertEqual(self._totals(), (15.5, 15.5))
		draft.cancel()
		self.assertEqual(self._totals(), (5.5, 5.5))

	def test_same_month_allows_several_submitted_allocations(self):
		first = self._allocate("2026-02-01", 2)
		second = self._allocate("2026-02-20", 7)
		self.assertEqual(self._totals(), (9, 9))
		self.assertEqual(
			task_allocation.get_same_task_allocations(
				self.task, self.employee, date(2026, 2, 1), exclude=second.name
			),
			[{"name": first.name, "hours": 2}],
		)

	def test_cancel_cannot_leave_submitted_timesheets_uncovered(self):
		first = self._allocate("2026-01-01", 10)
		self._submit_timesheet("2026-01-12", 6)
		with self.assertRaises(frappe.ValidationError):
			first.cancel()
		self._allocate("2026-01-05", 6)
		first.reload()
		first.cancel()

	def test_grid_sums_submitted_allocations_and_used_hours(self):
		self._allocate("2026-05-01", 4)
		self._allocate("2026-05-09", 1.5)
		self._allocate("2026-05-12", 100, submit=False)
		self._submit_timesheet("2026-01-20", 3)
		grid = task_allocation.get_allocation_grid(self.task)
		self.assertEqual(grid["months"], ["2026-01-01", "2026-02-01", "2026-03-01", "2026-05-01"])
		self.assertEqual(grid["allocated"], [[self.employee, "2026-05-01", 5.5]])
		self.assertEqual(grid["used"], [[self.employee, "2026-01-01", 3.0]])

	def test_grid_leaves_out_timesheets_without_an_employee(self):
		sheet = self._record("Timesheet", parent_project=self.project, docstatus=1)
		self._record(
			"Timesheet Detail",
			parent=sheet,
			parenttype="Timesheet",
			parentfield="time_logs",
			task=self.task,
			from_time="2026-01-20 09:00:00",
			hours=2,
		)
		grid = task_allocation.get_allocation_grid(self.task)
		self.assertEqual(grid["used"], [])
		self.assertTrue(all(row["employee"] for row in grid["employees"]))

	def test_allocations_move_with_the_task_project(self):
		self._allocate("2026-01-01", 10)
		other = self._record("Project", project_name="Allocation test " + frappe.generate_hash(length=12))
		task = frappe.get_doc("Task", self.task)
		task._doc_before_save = frappe.get_doc("Task", self.task)
		task.project = other
		task_events._move_allocations_with_task(task)
		self.assertEqual(frappe.db.get_value("Task Allocation", {"task": self.task}, "project"), other)
		self.assertEqual(frappe.db.get_value("Project", other, "custom_allocated_hours"), 10)
		self.assertEqual(frappe.db.get_value("Project", self.project, "custom_allocated_hours"), 0)

	def test_month_must_be_one_of_the_options(self):
		with self.assertRaises(frappe.ValidationError):
			task_allocation.get_month_start("Sept", "2026")

	def test_capacity_counts_every_task_but_the_excluded_record(self):
		mine = self._allocate("2026-02-01", 10)
		other_task = self._record("Task", subject="Allocation test two", project=self.project)
		self._budget(other_task)
		self._allocate("2026-02-01", 6, task=other_task)
		self._allocate("2026-02-01", 50, submit=False, task=other_task)
		capacity = task_allocation.get_capacity(self.employee, date(2026, 2, 1), exclude=mine.name)
		self.assertEqual(capacity["allocated"], 6)

	def test_over_capacity_warns_on_submit_but_submits(self):
		frappe.clear_messages()
		with patch.object(task_allocation, "get_available_hours", return_value=20):
			doc = self._allocate("2026-02-01", 25, submit=False)
			self.assertEqual(frappe.get_message_log(), [])
			doc.submit()
		self.assertEqual(doc.docstatus, 1)
		self.assertIn("5h over", " ".join(message["message"] for message in frappe.get_message_log()))

	def test_capacity_issue_reports_missing_standard_hours(self):
		with patch.object(frappe.db, "get_single_value", return_value=0):
			self.assertEqual(
				task_allocation.get_capacity_issue(self.employee, date(2026, 2, 1)),
				{"reason": "standard_hours_missing"},
			)

	def test_capacity_issue_distinguishes_employee_and_calendar_setup(self):
		person = frappe._dict(name=self.employee, employment_type="Part-time")
		report = frappe._dict(employees=[person], calendars={})
		with (
			patch.object(frappe.db, "get_single_value", return_value=7),
			patch.object(task_allocation, "WeeklyHours", return_value=report),
		):
			self.assertEqual(
				task_allocation.get_capacity_issue(self.employee, date(2026, 2, 1)),
				{"reason": "part_time"},
			)
			person.employment_type = "Full-time"
			self.assertEqual(
				task_allocation.get_capacity_issue(self.employee, date(2026, 2, 1)),
				{"reason": "holiday_list_missing"},
			)
			report.employees = []
			self.assertEqual(
				task_allocation.get_capacity_issue(self.employee, date(2026, 2, 1)),
				{"reason": "employee_unavailable"},
			)

	def test_available_hours_follow_holidays_and_attendance(self):
		standard_hours = frappe.db.get_single_value("HR Settings", "standard_working_hours")
		frappe.db.set_single_value("HR Settings", "standard_working_hours", 7)
		self.addCleanup(frappe.db.set_single_value, "HR Settings", "standard_working_hours", standard_hours)
		holidays = self._record(
			"Holiday List", holiday_list_name="Allocation test", from_date="2026-01-01", to_date="2026-12-31"
		)
		self._record(
			"Holiday List Assignment",
			applicable_for="Employee",
			assigned_to=self.employee,
			holiday_list=holidays,
			from_date="2026-01-01",
			docstatus=1,
		)
		weekends = [date(2026, 2, day) for day in (1, 7, 8, 14, 15, 21, 22, 28)]
		for day in [*weekends, date(2026, 2, 10)]:
			self._record(
				"Holiday",
				parent=holidays,
				parenttype="Holiday List",
				parentfield="holidays",
				holiday_date=day,
			)
		frappe.db.set_value(
			"Employee",
			self.employee,
			{"holiday_list": holidays, "status": "Active", "date_of_joining": "2020-01-01"},
		)
		for day, status in (("2026-02-11", "On Leave"), ("2026-02-12", "Half Day")):
			self._record(
				"Attendance", employee=self.employee, attendance_date=day, status=status, docstatus=1
			)
		self.assertEqual(task_allocation.get_available_hours(self.employee, date(2026, 2, 1)), 17.5 * 7)
		self.assertIsNone(task_allocation.get_available_hours(self.employee, date(2027, 2, 1)))
		self.assertEqual(
			task_allocation.get_capacity_issue(self.employee, date(2027, 2, 1)),
			{"reason": "holiday_list_out_of_range", "holiday_list": holidays},
		)


COPY_TASKS = {
	"T1": frappe._dict(
		exp_start_date=date(2025, 1, 14), exp_end_date=date(2025, 6, 30), project_start_date=None
	),
	"T2": frappe._dict(exp_start_date=None, exp_end_date=None, project_start_date=date(2026, 4, 1)),
}


class TestTaskTimeDistributionCopy(FrappeTestCase):
	def _row(self, task, month, hours, deliverables="", employee="E1"):
		return frappe._dict(
			task=task, employee=employee, month=month, hours=hours, deliverables=deliverables, row_name="r"
		)

	def test_monthly_rows_win_and_are_merged(self):
		allocations = copy_patch.build_allocations(
			[
				self._row("T1", "Jan 2025", 3),
				self._row("T1", "January", 2, "kickoff"),
				self._row("T1", "Sept 2025", 1),
				self._row("T1", "Feb 2025", 0),
			],
			[frappe._dict(task="T1", employee="E1", hours=100)],
			COPY_TASKS,
		)
		self.assertEqual(
			{key: entry["hours"] for key, entry in allocations.items()},
			{("T1", "E1", date(2025, 1, 1)): 5, ("T1", "E1", date(2025, 9, 1)): 1},
		)
		self.assertEqual(allocations[("T1", "E1", date(2025, 1, 1))]["deliverables"], ["kickoff"])

	def test_totals_without_months_land_in_the_end_month(self):
		allocations = copy_patch.build_allocations(
			[self._row("T1", "Feb 2025", 0)], [frappe._dict(task="T1", employee="E2", hours=40)], COPY_TASKS
		)
		self.assertEqual(allocations[("T1", "E2", date(2025, 6, 1))]["hours"], 40)

	def test_blank_month_on_undated_task_uses_project_start(self):
		allocations = copy_patch.build_allocations([self._row("T2", None, 21)], [], COPY_TASKS)
		self.assertEqual(list(allocations), [("T2", "E1", date(2026, 4, 1))])

	def test_task_connection_moves_from_task_time_distribution(self):
		frappe.db.delete(
			"DocType Link",
			{"parent": "Task", "link_doctype": ["in", ["Task Allocation", "Task Time Distribution"]]},
		)
		legacy = frappe.get_doc(
			{
				"doctype": "DocType Link",
				"parent": "Task",
				"parenttype": "Customize Form",
				"parentfield": "links",
				"group": "Links",
				"custom": 1,
				"link_doctype": "Task Time Distribution",
				"link_fieldname": "project_task",
			}
		)
		legacy.db_insert()
		copy_patch.link_task_to_allocations()
		self.assertEqual(
			frappe.db.get_value("DocType Link", legacy.name, ["link_doctype", "link_fieldname"]),
			("Task Allocation", "task"),
		)
		copy_patch.link_task_to_allocations()
		self.assertEqual(
			frappe.db.count("DocType Link", {"parent": "Task", "link_doctype": "Task Allocation"}), 1
		)

	def test_unreadable_month_fails(self):
		with self.assertRaises(frappe.ValidationError):
			copy_patch.build_allocations([self._row("T1", "Q3", 5)], [], COPY_TASKS)
