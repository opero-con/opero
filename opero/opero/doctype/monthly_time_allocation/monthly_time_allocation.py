import re
from datetime import date
from urllib.parse import quote

import frappe
from erpnext.setup.doctype.employee.employee import get_holiday_list_for_employee
from frappe import _
from frappe.model.document import Document
from frappe.utils import (
	add_months,
	escape_html,
	flt,
	get_first_day,
	get_last_day,
	get_link_to_form,
	getdate,
	today,
)

from opero.events.timesheet import get_submission_cutoff
from opero.opero.report.weekly_hours.weekly_hours import WeeklyHours

HOURS_TOLERANCE = 0.000001
MONTH_LOCK_BYPASS_ROLE = "Time Allocation Manager"
FREE_UNUSED_HOURS_LINK = "opero-free-unused-hours"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class MonthlyTimeAllocation(Document):
	"""Planned hours for one employee on one task in one month, edited in place."""

	def validate(self):
		self.month_start = get_month_start(self.month, self.year)
		self.project = frappe.db.get_value("Task", self.task, "project")
		self.validate_one_per_month()
		self.validate_month_open()
		self.validate_budget_row()
		self.validate_within_budget()
		self.validate_timesheets_stay_covered(flt(self.hours), self.previous_hours)
		self.warn_over_capacity()

	def on_update(self):
		self.update_totals()

	def on_trash(self):
		self.validate_month_open()
		self.validate_timesheets_stay_covered(0, flt(self.hours))

	def after_delete(self):
		self.update_totals()

	def free_unused_hours(self):
		"""Lower a past month to the hours submitted on timesheets, even when the month is locked."""
		if getdate(self.month_start) >= get_first_day(today()):
			frappe.throw(_("Only past months can be freed; {0} is still open.").format(self.month_label))
		self.hours = self.submitted_hours
		self.flags.free_unused_hours = True
		self.save()

	def update_totals(self):
		if not self.flags.skip_totals:
			update_allocated_totals(self.task)
			update_budget_usage(self.task, self.employee)

	@property
	def previous_hours(self):
		before = self.get_doc_before_save()
		return flt(before.hours) if before else 0

	def validate_one_per_month(self):
		other = get_same_task_allocations(self.task, self.employee, self.month_start, exclude=self.name)
		if other:
			frappe.throw(
				_("{0} already has an allocation on this task for {1}: {2}. Edit that one instead.").format(
					self.personnel_name or self.employee,
					self.month_label,
					get_link_to_form("Monthly Time Allocation", other[0].name),
				),
				title=_("Month already allocated"),
			)

	def validate_month_open(self):
		if self.flags.free_unused_hours or MONTH_LOCK_BYPASS_ROLE in frappe.get_roles():
			return
		cutoff = get_submission_cutoff(self.month_start)
		if getdate(today()) > cutoff:
			frappe.throw(
				_("{0} closed on {1}, when its timesheets were due. Ask a {2} to change it.").format(
					self.month_label, cutoff.strftime("%d %b %Y"), _(MONTH_LOCK_BYPASS_ROLE)
				),
				title=_("Month closed"),
			)

	def validate_timesheets_stay_covered(self, hours, previous):
		"""Refuse lowering a month below the hours already submitted on timesheets."""
		if hours >= previous:
			return
		submitted = self.submitted_hours
		if hours + HOURS_TOLERANCE >= submitted:
			return
		frappe.throw(
			_("{0} has submitted {1}h on this task for {2}, so the month cannot go below {1}h.").format(
				self.personnel_name or self.employee, f"{submitted:g}", self.month_label
			),
			title=_("Below submitted timesheets"),
		)

	def warn_over_capacity(self):
		capacity = get_capacity(self.employee, self.month_start, exclude=self.name)
		if capacity["available"] is None:
			return
		total = capacity["allocated"] + flt(self.hours)
		if total > capacity["available"] + HOURS_TOLERANCE:
			frappe.msgprint(
				_(
					"{0} has {1}h available in {2}; allocations across all tasks now total {3}h ({4}h over)."
				).format(
					self.personnel_name or self.employee,
					f"{capacity['available']:g}",
					self.month_label,
					f"{total:g}",
					f"{total - capacity['available']:g}",
				),
				title=_("Over available time"),
				indicator="orange",
			)

	def validate_budget_row(self):
		if not get_budget(self.task, self.employee):
			frappe.throw(
				_("No Time Budget for {0} on task {1}.").format(
					frappe.bold(self.personnel_name or self.employee),
					get_link_to_form(
						"Task",
						self.task,
						escape_html(frappe.db.get_value("Task", self.task, "subject") or self.task),
					),
				),
				title=_("No task budget"),
			)

	def validate_within_budget(self):
		"""Refuse raising hours past the person's task budget; lowering them is always allowed."""
		if flt(self.hours) <= self.previous_hours + HOURS_TOLERANCE:
			return
		budget = get_budget(self.task, self.employee)
		others = get_allocated_hours(task=self.task, employee=self.employee, name=("!=", self.name))
		if others + flt(self.hours) <= budget.hours + HOURS_TOLERANCE:
			return
		left = max(budget.hours - others, 0)
		limit = _("{0} can take at most {1}h of {2}'s {3}h budget").format(
			self.month_label,
			f"{left:g}",
			self.personnel_name or self.employee,
			f"{budget.hours:g}",
		)
		if others > HOURS_TOLERANCE:
			limit += _("; other months hold {0}h").format(f"{others:g}")
		frappe.throw(
			f"<p>{limit}.</p>"
			+ (
				get_unused_months_html(self.task, self.employee, exclude=self.name, limit=left)
				or f"<p>{_('Raise the budget to allocate more.')}</p>"
			),
			title=_("Over the task budget"),
		)

	@property
	def month_label(self):
		return f"{self.month} {self.year}"

	@property
	def submitted_hours(self):
		month = get_first_day(self.month_start)
		return flt(
			frappe.db.sql(
				"""
				SELECT SUM(tl.hours)
				FROM `tabTimesheet` ts JOIN `tabTimesheet Detail` tl ON tl.parent = ts.name
				WHERE ts.docstatus = 1 AND ts.employee = %s AND tl.task = %s
				  AND tl.from_time >= %s AND tl.from_time < %s
				""",
				(self.employee, self.task, month, add_months(month, 1)),
			)[0][0]
		)


def update_allocated_totals(task):
	"""Recompute the task's and its project's allocated hours from Monthly Time Allocation."""
	project = frappe.db.get_value("Task", task, "project")
	frappe.db.set_value(
		"Task", task, "custom_total_allocated", get_allocated_hours(task=task), update_modified=False
	)
	if project:
		update_project_allocated_hours(project)


def update_project_allocated_hours(project):
	frappe.db.set_value(
		"Project",
		project,
		"custom_allocated_hours",
		get_allocated_hours(project=project),
		update_modified=False,
	)


def get_allocated_hours(**filters):
	"""Sum of allocation hours matching the filters."""
	rows = frappe.get_all(
		"Monthly Time Allocation",
		filters=filters,
		fields=[{"SUM": "hours", "as": "hours"}],
	)
	return flt(rows[0].hours) if rows else 0


def get_budget(task, employee):
	"""The employee's Time Budget row on the task, or None."""
	rows = frappe.get_all(
		"Task Time Budget",
		filters={"parent": task, "parenttype": "Task", "personnel": employee},
		fields=["name", "hours", "committed", "overrun"],
		order_by="idx",
	)
	if len(rows) > 1:
		frappe.throw(_("Task {0} has more than one Time Budget row for {1}.").format(task, employee))
	if not rows:
		return None
	rows[0].hours = flt(rows[0].hours)
	rows[0].overrun = flt(rows[0].overrun)
	return rows[0]


def get_overrun(allocated, budget_hours):
	overrun = flt(allocated) - flt(budget_hours)
	return overrun if overrun > HOURS_TOLERANCE else 0


def get_budget_usage(task):
	"""Allocation hours per employee on the task."""
	rows = frappe.get_all(
		"Monthly Time Allocation",
		filters={"task": task},
		fields=["employee", "personnel_name", {"SUM": "hours", "as": "hours"}],
		group_by="employee, personnel_name",
	)
	return {row.employee: row for row in rows}


def update_budget_usage(task, employee):
	"""Store the employee's committed hours and overrun on their task budget row.

	Saving requires a budget row; the migration adds zero-budget rows for existing
	allocations that have none.
	"""
	usage = get_budget_usage(task).get(employee) or frappe._dict(hours=0)
	budget = get_budget(task, employee)
	overrun = get_overrun(usage.hours, budget.hours if budget else 0)
	values = {"committed": flt(usage.hours), "overrun": overrun}
	if budget:
		frappe.db.set_value("Task Time Budget", budget.name, values)
		return
	if not overrun:
		return
	frappe.get_doc(
		{
			"doctype": "Task Time Budget",
			"parent": task,
			"parenttype": "Task",
			"parentfield": "custom_budget",
			"idx": frappe.db.count("Task Time Budget", {"parent": task, "parenttype": "Task"}) + 1,
			"personnel": employee,
			"hours": 0,
			**values,
		}
	).db_insert()


def get_month_start(month, year):
	if not re.fullmatch(r"\d{4}", str(year or "")):
		frappe.throw(_("Year must be four digits, for example 2026."))
	if month not in MONTHS:
		frappe.throw(_("Month must be one of {0}.").format(", ".join(MONTHS)))
	return date(int(year), MONTHS.index(month) + 1, 1)


def get_available_hours(employee, month_start):
	"""Expected hours for the month under the Weekly Hours rules; None when unknown."""
	if not flt(frappe.db.get_single_value("HR Settings", "standard_working_hours")):
		return None
	report = WeeklyHours(
		frappe._dict(employee=employee, from_date=month_start, to_date=get_last_day(month_start))
	)
	person = next((row for row in report.employees if row.name == employee), None)
	hours = [report.get_expected_hours(person, week) for week in report.weeks] if person else [None]
	return None if None in hours else sum(hours)


def get_capacity(employee, month_start, exclude=None):
	"""Available hours and allocated hours across all tasks, leaving out one record."""
	filters = {"employee": employee, "month_start": month_start}
	if exclude:
		filters["name"] = ("!=", exclude)
	return {
		"available": get_available_hours(employee, month_start),
		"allocated": get_allocated_hours(**filters),
	}


def get_capacity_issue(employee, month_start):
	"""Explain an unavailable monthly capacity using the same working-time rules."""
	if not flt(frappe.db.get_single_value("HR Settings", "standard_working_hours")):
		return {"reason": "standard_hours_missing"}
	report = WeeklyHours(
		frappe._dict(employee=employee, from_date=month_start, to_date=get_last_day(month_start))
	)
	person = next((row for row in report.employees if row.name == employee), None)
	if not person:
		return {"reason": "employee_unavailable"}
	if person.employment_type == "Part-time":
		return {"reason": "part_time"}
	calendar = report.calendars.get(employee)
	if not calendar:
		return {"reason": "holiday_list_missing"}
	days = [day for day in report.get_days_in_range() if report.is_employed(person, day)]
	if any(not calendar.from_date <= day <= calendar.to_date for day in days):
		return {
			"reason": "holiday_list_out_of_range",
			"holiday_list": get_holiday_list_for_employee(employee, raise_exception=False),
		}
	return {"reason": "employee_unavailable"}


def get_same_task_allocations(task, employee, month_start, exclude=None):
	"""Other allocations for the same task, employee, and month."""
	filters = {"task": task, "employee": employee, "month_start": month_start}
	if exclude:
		filters["name"] = ("!=", exclude)
	return frappe.get_all(
		"Monthly Time Allocation", filters=filters, fields=["name", "hours"], order_by="creation"
	)


def get_month_fields(value):
	"""Month, Year, and Month Start for any date in that month."""
	month_start = get_first_day(value)
	return {"month": MONTHS[month_start.month - 1], "year": str(month_start.year), "month_start": month_start}


def get_months(start, end):
	"""First day of every month from start to end; empty when either is missing."""
	months = []
	month = get_first_day(start) if start and end else None
	while month and month <= get_first_day(end):
		months.append(month)
		month = add_months(month, 1)
	return months


def get_distribution(task, employee, include_past=False):
	"""Spread the unallocated budget over task months with no allocation, from this month unless asked."""
	remaining = get_unallocated_hours(task, employee)
	this_month = get_first_day(today())
	task_months = get_months(*frappe.db.get_value("Task", task, ["exp_start_date", "exp_end_date"]))
	if not task_months:
		frappe.throw(_("Set the task's From and To dates before distributing."))
	months = task_months if include_past else [month for month in task_months if month >= this_month]
	allocated = get_allocated_hours_by_month(task, employee)
	open_months = [month for month in months if not allocated.get(month)]
	weights = [get_available_hours(employee, month) for month in open_months]
	evenly = None in weights or not sum(weights)
	if evenly:
		weights = [1] * len(open_months)
	shares = dict(zip(open_months, spread_hours(remaining, weights), strict=True)) if open_months else {}
	return {
		"remaining": remaining,
		"evenly": evenly,
		"months": [
			{
				**get_month_fields(month),
				"month_start": str(month),
				"allocated": allocated.get(month, 0),
				"hours": shares.get(month, 0),
			}
			for month in months
		],
	}


def get_unallocated_hours(task, employee):
	"""The person's task budget less their allocations; refuses when none is left."""
	budget = get_budget(task, employee)
	if not budget:
		frappe.throw(_("No Time Budget for {0} on this task.").format(employee))
	remaining = budget.hours - sum(get_allocated_hours_by_month(task, employee).values())
	if remaining <= HOURS_TOLERANCE:
		frappe.throw(
			_("Nothing left to distribute: allocations already use the {0}h budget.").format(
				f"{budget.hours:g}"
			)
		)
	return remaining


def get_allocated_hours_by_month(task, employee):
	"""Allocation hours per month start."""
	rows = frappe.get_all(
		"Monthly Time Allocation",
		filters={"task": task, "employee": employee},
		fields=["month_start", {"SUM": "hours", "as": "hours"}],
		group_by="month_start",
	)
	return {getdate(row.month_start): flt(row.hours) for row in rows}


def spread_hours(total, weights):
	"""Split total by weight in half hours; the last share takes the rounding difference."""
	whole = sum(weights)
	shares = [round(total * weight / whole * 2) / 2 for weight in weights[:-1]]
	return [*shares, max(round(total - sum(shares), 2), 0)]


def create_distribution(task, employee, rows):
	"""Add each row's hours to its month's allocation and return the allocation names."""
	rows = [row for row in rows if flt(row.get("hours")) > 0]
	remaining = get_unallocated_hours(task, employee)
	total = sum(flt(row["hours"]) for row in rows)
	if total > remaining + HOURS_TOLERANCE:
		frappe.throw(
			_("These months add up to {0}h, but only {1}h of the budget is left to allocate.").format(
				f"{total:g}", f"{remaining:g}"
			)
			+ get_unused_months_html(task, employee)
		)
	names = []
	for row in rows:
		doc = get_month_allocation(task, employee, get_month_start(row["month"], row["year"]))
		doc.hours = flt(doc.hours) + flt(row["hours"])
		doc.save()
		names.append(doc.name)
	return names


def get_unused_months(task, employee, exclude=None):
	"""Past months whose allocation is more than the hours submitted on timesheets."""
	rows = frappe.db.sql(
		"""
		SELECT a.name, a.month, a.year, a.hours, IFNULL(SUM(tl.hours), 0) AS used
		FROM `tabMonthly Time Allocation` a
		LEFT JOIN `tabTimesheet` ts ON ts.employee = a.employee AND ts.docstatus = 1
		LEFT JOIN `tabTimesheet Detail` tl ON tl.parent = ts.name AND tl.task = a.task
			AND tl.from_time >= a.month_start AND tl.from_time < a.month_start + INTERVAL 1 MONTH
		WHERE a.task = %s AND a.employee = %s AND a.month_start < %s AND a.name != %s
		GROUP BY a.name, a.month, a.year, a.hours, a.month_start
		HAVING a.hours - used > %s
		ORDER BY a.month_start
		""",
		(task, employee, get_first_day(today()), exclude or "", HOURS_TOLERANCE),
		as_dict=True,
	)
	return [frappe._dict(row, unused=flt(row.hours - row.used, 2)) for row in rows]


def get_unused_months_html(task, employee, exclude=None, limit=None):
	"""Unused past months with a Free link each, for budget messages; empty when there are none.

	Messages keep links but not buttons, so free_unused_hours.js handles the link's fragment.
	A limit (the hours the refused month could take) lets it fill in the hours that now fit.
	"""
	months = get_unused_months(task, employee, exclude)
	if not months:
		return ""
	items = "".join(
		'<li>{} <a href="#{}={}{}">{}</a></li>'.format(
			_("{0}: {1}h allocated, {2}h logged.").format(
				f"{row.month} {row.year}", f"{flt(row.hours):g}", f"{flt(row.used):g}"
			),
			FREE_UNUSED_HOURS_LINK,
			quote(row.name),
			"" if limit is None else f"&limit={limit:g}",
			_("Free {0}h").format(f"{row.unused:g}"),
		)
		for row in months
	)
	return f"<p>{_('Free unused hours:')}</p><ul>{items}</ul>"


def get_month_allocation(task, employee, month_start):
	"""The month's allocation, or a new unsaved one when there is none yet."""
	same = get_same_task_allocations(task, employee, month_start)
	if same:
		return frappe.get_doc("Monthly Time Allocation", same[0].name)
	return frappe.get_doc(
		{
			"doctype": "Monthly Time Allocation",
			"task": task,
			"employee": employee,
			**get_month_fields(month_start),
		}
	)


def set_allocation(task, employee, month_start, hours, deliverables=None):
	"""Save one month's hours and Deliverables and return its name; clearing both deletes the month."""
	doc = get_month_allocation(task, employee, getdate(month_start))
	if not flt(hours) and not (deliverables or "").strip():
		if not doc.is_new():
			doc.delete()
		return None
	doc.update({"hours": flt(hours), "deliverables": deliverables})
	doc.save()
	return doc.name


def get_allocation_grid(task):
	"""Allocation and timesheet hours per employee and month for the Task form grid."""
	allocations = frappe.get_all(
		"Monthly Time Allocation",
		filters={"task": task},
		fields=[
			"employee",
			"personnel_name as employee_name",
			"month_start",
			{"SUM": "hours", "as": "hours"},
		],
		group_by="employee, personnel_name, month_start",
		order_by="personnel_name, month_start",
	)
	used = frappe.db.sql(
		"""
		SELECT ts.employee, ts.employee_name, DATE_FORMAT(tl.from_time, '%%Y-%%m-01') AS month,
			SUM(tl.hours) AS hours
		FROM `tabTimesheet` ts JOIN `tabTimesheet Detail` tl ON tl.parent = ts.name
		WHERE ts.docstatus = 1 AND tl.task = %s AND IFNULL(ts.employee, '') != ''
		GROUP BY ts.employee, ts.employee_name, DATE_FORMAT(tl.from_time, '%%Y-%%m-01')
		""",
		task,
		as_dict=True,
	)
	start, end = frappe.db.get_value("Task", task, ["exp_start_date", "exp_end_date"])
	months = {str(row.month_start) for row in allocations} | {row.month for row in used}
	months |= {str(month) for month in get_months(start, end)}
	budgets = frappe.db.sql(
		"""
		SELECT b.personnel AS employee, e.employee_name, b.hours, b.overrun
		FROM `tabTask Time Budget` b LEFT JOIN `tabEmployee` e ON e.name = b.personnel
		WHERE b.parent = %s AND b.parenttype = 'Task' AND IFNULL(b.personnel, '') != ''
		""",
		task,
		as_dict=True,
	)
	employees = {row.employee: row.employee_name for row in allocations + used + budgets}
	return {
		"budgets": {
			row.employee: {
				"hours": flt(row.hours),
				"overrun": flt(row.overrun),
			}
			for row in budgets
		},
		"months": sorted(months),
		"employees": [
			{"employee": employee, "employee_name": name or employee}
			for employee, name in sorted(employees.items(), key=lambda item: (item[1] or item[0]).lower())
		],
		"allocated": [[row.employee, str(row.month_start), flt(row.hours)] for row in allocations],
		"used": [[row.employee, row.month, flt(row.hours)] for row in used],
		"can_create": bool(frappe.has_permission("Monthly Time Allocation", "create")),
	}
