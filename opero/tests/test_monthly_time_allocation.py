"""Monthly Time Allocation editing, month lock, derived totals, capacity, and the Task grid."""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from opero.events import task as task_events
from opero.events.project import get_budget_unit
from opero.opero.doctype.monthly_time_allocation import monthly_time_allocation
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
			"Task Time Budget",
			parent=self.task,
			parenttype="Task",
			parentfield="custom_budget",
			personnel=employee or self.employee,
			hours=hours,
		)

	def _allocate(self, hours, month="Feb"):
		return frappe.get_doc(
			dict(
				doctype="Monthly Time Allocation",
				task=self.task,
				employee=self.employee,
				month=month,
				year="2026",
				hours=hours,
			)
		).insert()

	def _save_task(self, edit):
		task = frappe.get_doc("Task", self.task)
		task._doc_before_save = frappe.get_doc("Task", self.task)
		edit(task)
		task_events.validate_task(task)
		return task

	def _row(self):
		budget = monthly_time_allocation.get_budget(self.task, self.employee)
		return (budget.hours, flt(budget.committed), budget.overrun) if budget else None

	def test_allocation_within_budget_has_no_overrun(self):
		self._budget(20)
		self._allocate(12)
		self.assertEqual(self._row(), (20, 12, 0))

	def test_allocation_past_the_budget_is_refused(self):
		self._budget(20)
		self._allocate(12)
		with self.assertRaisesRegex(
			frappe.ValidationError, "Mar 2026 can take at most 8h of .*20h budget; other months hold 12h"
		):
			self._allocate(10, month="Mar")
		self.assertEqual(self._row(), (20, 12, 0))

	def test_allocation_up_to_the_budget_saves(self):
		self._budget(20)
		self._allocate(12)
		self._allocate(8, month="Mar")
		self.assertEqual(self._row(), (20, 20, 0))

	def _lower_budget(self, hours):
		frappe.db.set_value("Task Time Budget", {"parent": self.task}, "hours", hours)
		monthly_time_allocation.update_budget_usage(self.task, self.employee)

	def _edit(self, allocation, hours):
		allocation.reload()
		allocation.hours = hours
		allocation.save()

	def test_editing_can_reduce_an_existing_overrun(self):
		self._budget(20)
		allocation = self._allocate(12)
		self._lower_budget(10)
		self._edit(allocation, 11)
		self.assertEqual(self._row(), (10, 11, 1))

	def test_editing_cannot_grow_an_existing_overrun(self):
		self._budget(20)
		allocation = self._allocate(12)
		self._lower_budget(10)
		with self.assertRaisesRegex(
			frappe.ValidationError,
			"Feb 2026 can take at most 10h of .*10h budget\\.</p><p>Raise the budget to allocate more",
		):
			self._edit(allocation, 13)

	def test_allocation_without_budget_row_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._allocate(8)
		self.assertIsNone(self._row())

	def test_zero_budget_row_refuses_allocations(self):
		self._budget(0)
		with self.assertRaises(frappe.ValidationError):
			self._allocate(8)

	def test_deleting_clears_the_overrun(self):
		self._budget(20)
		allocation = self._allocate(12)
		self._lower_budget(10)
		allocation.delete()
		self.assertEqual(self._row(), (10, 0, 0))

	def test_task_budget_edits_recalculate_the_overrun(self):
		self._budget(20)
		self._allocate(12)

		def set_budget(hours):
			return lambda task: setattr(task.custom_budget[0], "hours", hours)

		lowered = self._save_task(set_budget(10))
		self.assertEqual(lowered.custom_budget[0].overrun, 2)
		raised = self._save_task(set_budget(30))
		row = raised.custom_budget[0]
		self.assertEqual((row.committed, row.overrun), (12, 0))

	def test_rows_of_people_with_allocations_cannot_be_removed(self):
		self._budget(20)
		self._allocate(12)
		with self.assertRaises(frappe.ValidationError):
			self._save_task(lambda task: task.set("custom_budget", []))

	def test_budget_rows_are_edited_in_the_time_budget_table(self):
		field = frappe.get_meta("Task").get_field("custom_budget")
		self.assertEqual((field.label, field.options, field.hidden), ("Time Budget", "Task Time Budget", 1))

	def test_task_shows_its_total_budget(self):
		meta = frappe.get_meta("Task")
		field = meta.get_field("expected_time")
		self.assertEqual((field.label, field.read_only, field.hidden), ("Total Budget", 1, 0))
		for removed in ("custom_total_allocated", "custom_total_days", "custom_total_hours"):
			self.assertIsNone(meta.get_field(removed))

	def test_total_budget_follows_the_time_budget_rows(self):
		self._budget(20)
		self._budget(
			12.5, employee=self._record("Employee", first_name="Budget other", employee_name="Budget other")
		)
		self.assertEqual(self._save_task(lambda task: None).expected_time, 32.5)
		mine = [
			row for row in frappe.get_doc("Task", self.task).custom_budget if row.personnel == self.employee
		]
		self.assertEqual(self._save_task(lambda task: task.set("custom_budget", mine)).expected_time, 20)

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
		self.assertEqual(monthly_time_allocation.spread_hours(10, [1, 1, 1]), [3.5, 3.5, 3.0])
		self.assertEqual(monthly_time_allocation.spread_hours(9, [140, 70]), [6.0, 3.0])

	def _date_task(self):
		frappe.db.set_value("Task", self.task, {"exp_start_date": "2026-01-15", "exp_end_date": "2026-03-10"})

	def _distribution(self, today="2026-01-10", include_past=False):
		with patch.object(monthly_time_allocation, "today", return_value=today):
			return monthly_time_allocation.get_distribution(
				self.task, self.employee, include_past=include_past
			)

	def test_distribution_fills_only_months_with_nothing_allocated(self):
		self._date_task()
		self._budget(20)
		self._allocate(2, month="Jan")
		self._allocate(3, month="Mar")
		plan = self._distribution()
		self.assertEqual((plan["remaining"], plan["evenly"]), (15, True))
		self.assertEqual(
			[(row["month"], row["allocated"], row["hours"]) for row in plan["months"]],
			[("Jan", 2.0, 0), ("Feb", 0, 15.0), ("Mar", 3.0, 0)],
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
		self._allocate(3, month="Feb")
		plan = self._distribution(today="2026-03-05", include_past=True)
		self.assertEqual(
			[(row["month"], row["allocated"], row["hours"]) for row in plan["months"]],
			[("Jan", 0, 4.5), ("Feb", 3.0, 0), ("Mar", 0, 4.5)],
		)

	def test_distribution_leaves_top_ups_to_the_pm_when_every_month_has_hours(self):
		self._date_task()
		self._budget(20)
		for month in ("Jan", "Feb", "Mar"):
			self._allocate(2, month=month)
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
		with patch.object(monthly_time_allocation, "get_available_hours", side_effect=[140, 70, 70]):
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
		self._allocate(5)
		with self.assertRaises(frappe.ValidationError):
			self._distribution()

	def test_create_distribution_allocates_months_with_hours(self):
		self._budget(20)
		names = monthly_time_allocation.create_distribution(
			self.task,
			self.employee,
			[{"month": "Jan", "year": "2026", "hours": 4}, {"month": "Feb", "year": 2026, "hours": 0}],
		)
		self.assertEqual(len(names), 1)
		self.assertEqual(frappe.db.get_value("Monthly Time Allocation", names[0], "hours"), 4)

	def test_create_distribution_adds_to_a_month_already_allocated(self):
		self._budget(20)
		allocation = self._allocate(3, month="Mar")
		names = monthly_time_allocation.create_distribution(
			self.task, self.employee, [{"month": "Mar", "year": "2026", "hours": 6}]
		)
		self.assertEqual(names, [allocation.name])
		self.assertEqual(frappe.db.get_value("Monthly Time Allocation", allocation.name, "hours"), 9)

	def test_create_distribution_refuses_more_than_is_left(self):
		self._budget(10)
		self._allocate(4)
		with self.assertRaisesRegex(frappe.ValidationError, "add up to 7h, but only 6h"):
			monthly_time_allocation.create_distribution(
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
		allocation = self._allocate(1)
		frappe.db.delete("Task Time Budget", {"parent": self.task})
		self._budget(3)
		self._budget(4)
		other = self._record("Employee", first_name="Budget other", employee_name="Budget other")
		frappe.db.set_value(
			"Monthly Time Allocation", allocation.name, {"employee": other, "hours": 9, "docstatus": 1}
		)
		with patch.object(budget_patch, "show_hours_budget"):
			budget_patch.execute()
		self.assertEqual(self._row(), (7, 0, 0))
		added = monthly_time_allocation.get_budget(self.task, other)
		self.assertEqual((added.hours, added.committed, added.overrun), (0, 9, 9))


class TestMonthlyTimeAllocation(FrappeTestCase):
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
			"Task Time Budget",
			parent=task,
			parenttype="Task",
			parentfield="custom_budget",
			personnel=self.employee,
			hours=1000,
		)

	def _allocate(self, day, hours, task=None):
		month = monthly_time_allocation.get_month_fields(day)
		return frappe.get_doc(
			dict(
				doctype="Monthly Time Allocation",
				task=task or self.task,
				employee=self.employee,
				month=month["month"],
				year=month["year"],
				hours=hours,
			)
		).insert()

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
		return frappe.db.get_value("Project", self.project, "custom_allocated_hours")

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
				doctype="Monthly Time Allocation",
				task=self.task,
				employee=self.employee,
				month="Feb",
				year="26",
				hours=1,
			)
		)
		with self.assertRaises(frappe.ValidationError):
			doc.insert()

	def test_totals_follow_saves_edits_and_deletes(self):
		first = self._allocate("2026-01-01", 10)
		self.assertEqual(self._totals(), 10)
		self._allocate("2026-02-01", 5.5)
		first.hours = 4
		first.save()
		self.assertEqual(self._totals(), 9.5)
		first.delete()
		self.assertEqual(self._totals(), 5.5)

	def test_one_allocation_per_person_task_and_month(self):
		self._allocate("2026-02-01", 2)
		with self.assertRaisesRegex(frappe.ValidationError, "Edit that one instead"):
			self._allocate("2026-02-20", 7)
		self._allocate("2026-03-01", 7)
		self.assertEqual(self._totals(), 9)

	def test_month_cannot_go_below_submitted_timesheets(self):
		allocation = self._allocate("2026-01-01", 10)
		self._submit_timesheet("2026-01-12", 6)
		allocation.hours = 5
		with self.assertRaisesRegex(frappe.ValidationError, "cannot go below 6h"):
			allocation.save()
		allocation.reload()
		with self.assertRaisesRegex(frappe.ValidationError, "cannot go below 6h"):
			allocation.delete()
		allocation.hours = 6
		allocation.save()

	def test_month_locks_after_its_timesheet_cutoff_except_for_the_manager(self):
		allocation = self._allocate("2026-01-01", 10)

		def check(day, role):
			with (
				patch.object(monthly_time_allocation, "today", return_value=day),
				patch.object(frappe, "get_roles", return_value=[role]),
			):
				allocation.validate_month_open()

		check("2026-02-03", "Projects Manager")
		with self.assertRaisesRegex(frappe.ValidationError, "closed on 03 Feb 2026"):
			check("2026-02-04", "Projects Manager")
		check("2026-02-04", "Time Allocation Manager")

	def test_unused_past_months_are_listed_and_freed_even_when_locked(self):
		october = self._allocate("2026-10-01", 17)
		self._allocate("2026-12-01", 40)
		self._submit_timesheet("2026-10-14", 14)
		with patch.object(monthly_time_allocation, "today", return_value="2026-12-09"):
			unused = monthly_time_allocation.get_unused_months(self.task, self.employee)
			self.assertEqual([(row.name, row.used, row.unused) for row in unused], [(october.name, 14, 3)])
			with patch.object(monthly_time_allocation, "CUTOFF_BYPASS_ROLE", "No such role"):
				october.reload()
				october.free_unused_hours()
		self.assertEqual(frappe.db.get_value("Monthly Time Allocation", october.name, "hours"), 14)
		self.assertEqual(self._totals(), 54)

	def test_the_current_month_cannot_be_freed(self):
		december = self._allocate("2026-12-01", 5)
		with patch.object(monthly_time_allocation, "today", return_value="2026-12-09"):
			with self.assertRaisesRegex(frappe.ValidationError, "Only past months"):
				december.free_unused_hours()

	def test_over_budget_message_offers_to_free_unused_months(self):
		frappe.db.set_value("Task Time Budget", {"parent": self.task}, "hours", 20)
		october = self._allocate("2026-10-01", 17)
		with (
			patch.object(monthly_time_allocation, "today", return_value="2026-12-09"),
			self.assertRaises(frappe.ValidationError),
		):
			self._allocate("2026-12-01", 5)
		message = frappe.get_message_log()[-1]["message"]
		self.assertIn(
			"Dec 2026 can take at most 3h of Allocation test's 20h budget; other months hold 17h.", message
		)
		self.assertIn("Free unused hours:", message)
		self.assertIn("Oct 2026: 17h allocated, 0h logged.", message)
		self.assertIn(f'<a href="#opero-free-unused-hours={october.name}&amp;limit=3"', message)
		self.assertIn(">Free 17h</a>", message)

	def test_set_allocation_edits_the_month_in_place_and_clearing_deletes_it(self):
		name = monthly_time_allocation.set_allocation(self.task, self.employee, "2026-02-01", 4, "Plan")
		self.assertEqual(
			monthly_time_allocation.set_allocation(self.task, self.employee, "2026-02-01", 6, "Plan\nReport"),
			name,
		)
		self.assertEqual(
			frappe.db.get_value("Monthly Time Allocation", name, ["hours", "deliverables"]),
			(6, "Plan\nReport"),
		)
		self.assertIsNone(
			monthly_time_allocation.set_allocation(self.task, self.employee, "2026-02-01", 0, " ")
		)
		self.assertFalse(frappe.db.exists("Monthly Time Allocation", name))
		self.assertEqual(self._totals(), 0)

	def test_grid_shows_allocations_and_used_hours(self):
		self._allocate("2026-05-01", 5.5)
		self._submit_timesheet("2026-01-20", 3)
		grid = monthly_time_allocation.get_allocation_grid(self.task)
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
		grid = monthly_time_allocation.get_allocation_grid(self.task)
		self.assertEqual(grid["used"], [])
		self.assertTrue(all(row["employee"] for row in grid["employees"]))

	def test_allocations_move_with_the_task_project(self):
		self._allocate("2026-01-01", 10)
		other = self._record("Project", project_name="Allocation test " + frappe.generate_hash(length=12))
		task = frappe.get_doc("Task", self.task)
		task._doc_before_save = frappe.get_doc("Task", self.task)
		task.project = other
		task_events._move_allocations_with_task(task)
		self.assertEqual(
			frappe.db.get_value("Monthly Time Allocation", {"task": self.task}, "project"), other
		)
		self.assertEqual(frappe.db.get_value("Project", other, "custom_allocated_hours"), 10)
		self.assertEqual(frappe.db.get_value("Project", self.project, "custom_allocated_hours"), 0)

	def test_month_must_be_one_of_the_options(self):
		with self.assertRaises(frappe.ValidationError):
			monthly_time_allocation.get_month_start("Sept", "2026")

	def test_capacity_counts_every_task_but_the_excluded_record(self):
		mine = self._allocate("2026-02-01", 10)
		other_task = self._record("Task", subject="Allocation test two", project=self.project)
		self._budget(other_task)
		self._allocate("2026-02-01", 6, task=other_task)
		capacity = monthly_time_allocation.get_capacity(self.employee, date(2026, 2, 1), exclude=mine.name)
		self.assertEqual(capacity["allocated"], 6)

	def test_over_capacity_warns_but_saves(self):
		frappe.clear_messages()
		with patch.object(monthly_time_allocation, "get_available_hours", return_value=20):
			doc = self._allocate("2026-02-01", 25)
		self.assertTrue(frappe.db.exists("Monthly Time Allocation", doc.name))
		self.assertIn("5h over", " ".join(message["message"] for message in frappe.get_message_log()))

	def test_capacity_issue_reports_missing_standard_hours(self):
		with patch.object(frappe.db, "get_single_value", return_value=0):
			self.assertEqual(
				monthly_time_allocation.get_capacity_issue(self.employee, date(2026, 2, 1)),
				{"reason": "standard_hours_missing"},
			)

	def test_capacity_issue_distinguishes_employee_and_calendar_setup(self):
		person = frappe._dict(name=self.employee, employment_type="Part-time")
		report = frappe._dict(employees=[person], calendars={})
		with (
			patch.object(frappe.db, "get_single_value", return_value=7),
			patch.object(monthly_time_allocation, "WeeklyHours", return_value=report),
		):
			self.assertEqual(
				monthly_time_allocation.get_capacity_issue(self.employee, date(2026, 2, 1)),
				{"reason": "part_time"},
			)
			person.employment_type = "Full-time"
			self.assertEqual(
				monthly_time_allocation.get_capacity_issue(self.employee, date(2026, 2, 1)),
				{"reason": "holiday_list_missing"},
			)
			report.employees = []
			self.assertEqual(
				monthly_time_allocation.get_capacity_issue(self.employee, date(2026, 2, 1)),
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
		self.assertEqual(
			monthly_time_allocation.get_available_hours(self.employee, date(2026, 2, 1)), 17.5 * 7
		)
		self.assertIsNone(monthly_time_allocation.get_available_hours(self.employee, date(2027, 2, 1)))
		self.assertEqual(
			monthly_time_allocation.get_capacity_issue(self.employee, date(2027, 2, 1)),
			{"reason": "holiday_list_out_of_range", "holiday_list": holidays},
		)
