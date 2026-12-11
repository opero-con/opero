"""Timesheet validators ported from FC Server Scripts."""

from __future__ import annotations

from collections import Counter
from datetime import timedelta
from math import isfinite
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import (
	add_to_date,
	escape_html,
	flt,
	get_datetime,
	get_first_day,
	get_timedelta,
	getdate,
	nowdate,
)
from frappe.utils.user import get_users_with_role

from opero.entity import resolve_company
from opero.events.comment import get_mention_html
from opero.events.project import get_rate_factor

SUBMISSION_CUTOFF_DAY = 3
DEFAULT_WORK_DAY_START = "08:30:00"
# The accountant's role: submits timesheets after the cutoff and changes allocations in closed months.
CUTOFF_BYPASS_ROLE = "Time Allocation Manager"
SUBMITTED_WORKFLOW_STATE = "Submitted"
ASK_ACCOUNTANT_LINK = "opero-ask-late-submission"


def validate_timesheet(doc, _method=None):
	_validate_budgeted_project(doc)
	_set_week_of_month(doc)
	_anti_spill(doc)
	# Hours count against allocations from Submitted, so saving a draft, rejecting or approving is not checked.
	if doc.get("workflow_state") == SUBMITTED_WORKFLOW_STATE:
		_validate_allocated_hours(doc)
		_validate_cutoff_on_submit(doc)


def get_budgeted_projects(employee):
	"""Projects with a positive Monthly Time Allocation in any month."""
	if not employee:
		return []
	return [
		row.project
		for row in frappe.db.sql(
			"""
			SELECT DISTINCT task.project
			FROM `tabMonthly Time Allocation` allocation
			JOIN `tabTask` task ON task.name = allocation.task
			WHERE allocation.employee = %s AND allocation.hours > 0 AND COALESCE(task.project, '') != ''
			""",
			(employee,),
			as_dict=True,
		)
	]


def _validate_budgeted_project(doc):
	if not doc.parent_project:
		frappe.throw("Select a Project.", title="Project required")
	if doc.employee and doc.parent_project not in get_budgeted_projects(doc.employee):
		frappe.throw(
			"Select a project with a Monthly Time Allocation for this personnel.",
			title="No project allocation",
		)


def use_company_currency(doc, _method=None):
	"""Without a customer, log time in the project company's currency, not the site default.

	Runs before ERPNext's validate sets the exchange rate, which would otherwise look
	for a rate between the site default and the company currency.
	"""
	if doc.customer or doc.get("_action") == "update_after_submit":
		return
	company = resolve_company(doc) or doc.company
	currency = company and frappe.db.get_value("Company", company, "default_currency")
	if currency:
		doc.currency = currency


def set_rate_factors(doc, _method=None):
	"""Each row is costed by its project's rate factor; a changed rate factor clears the old rates."""
	if doc.get("_action") == "update_after_submit":
		return
	for row in doc.time_logs or []:
		rate_factor = get_rate_factor(row.project or doc.parent_project)
		if row.activity_type != rate_factor:
			row.activity_type = rate_factor
			row.costing_rate = row.billing_rate = 0


def generate_daily_times(doc, _method=None):
	"""Place retrospective hours in free intervals from the configured day start."""
	previous = doc.get_doc_before_save()
	if doc.docstatus == 2 or (previous and previous.docstatus == 1):
		return
	rows = list(doc.time_logs or [])
	if not rows:
		return
	if not doc.employee:
		frappe.throw("Select Personnel before recording working hours.")
	if any(not row.from_time for row in rows):
		frappe.throw("Select a work date in From Time for every entry.")
	dates = {getdate(row.from_time) for row in rows}
	if len(dates) != 1:
		frappe.throw("All entries must use the same work date. Use a separate timesheet for another day.")
	day = get_datetime(next(iter(dates)))
	for row in rows:
		hours = float(row.hours or 0)
		if not isfinite(hours) or hours <= 0:
			frappe.throw(f"Row {row.idx}: Hours must be greater than zero.")
	# Serialize all of this employee's saves, including drafts, before reading reservations.
	frappe.db.sql("SELECT name FROM `tabEmployee` WHERE name = %s FOR UPDATE", (doc.employee,))
	end = day + timedelta(days=1)
	occupied = frappe.db.sql(
		"""
		SELECT tl.from_time, tl.to_time, tl.hours
		FROM `tabTimesheet` ts JOIN `tabTimesheet Detail` tl ON tl.parent = ts.name
		WHERE ts.employee = %(employee)s AND ts.docstatus < 2 AND ts.name != %(name)s
		  AND tl.from_time < %(end)s AND tl.to_time > %(start)s
		ORDER BY tl.from_time FOR UPDATE
		""",
		{"employee": doc.employee, "name": doc.name or "", "start": day, "end": end},
		as_dict=True,
	)
	intervals = [(get_datetime(r.from_time), get_datetime(r.to_time)) for r in occupied]
	start_offset = get_timedelta(get_work_day_start())
	if not timedelta() <= start_offset < timedelta(days=1):
		frappe.throw("Timesheet starts at must be within the day.")
	cursor = day + start_offset
	for row in rows:
		duration = timedelta(seconds=round(float(row.hours) * 3600))
		if duration <= timedelta():
			frappe.throw(f"Row {row.idx}: Hours must represent at least one second.")
		for start, finish in intervals:
			if finish <= cursor:
				continue
			if cursor + duration <= start:
				break
			cursor = max(cursor, finish)
		if cursor + duration > end:
			frappe.throw("These hours cannot fit on the work date. Correct the hours or start time.")
		row.from_time = cursor
		row.to_time = cursor + duration
		cursor = row.to_time


def get_work_day_start():
	"""HR Settings' Timesheet starts at, or 08:30 when it is empty.

	get_single_value reads an empty Time field as midnight, so read the settings document instead.
	A stored 00:00:00 is kept.
	"""
	start = frappe.get_cached_doc("HR Settings").get("custom_work_day_starts_at")
	return DEFAULT_WORK_DAY_START if start in (None, "") else start


def week_of_month(from_time):
	"""Monday-Sunday weeks, with the partial week containing the 1st as Week 1."""
	if not from_time:
		return ""
	date = get_datetime(from_time)
	week = (date.day - 1 + date.replace(day=1).weekday()) // 7 + 1
	return f"Week {week}"


def _set_week_of_month(doc):
	for row in doc.time_logs or []:
		row.custom_week_of_month = week_of_month(row.from_time)


def before_submit_timesheet(doc, _method=None):
	_warn_missing_personnel_rates(doc)
	if not doc.get("workflow_state"):
		_validate_allocated_hours(doc)
	_validate_cutoff_on_submit(doc)


def _safe_html(value) -> str:
	try:
		return escape_html(str(value or ""))
	except Exception:
		text = str(value or "")
		return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _pm_name_from_parent_project(parent_project: str | None) -> str | None:
	if not parent_project:
		return None
	emp_id = frappe.db.get_value("Project", parent_project, "custom_project_manager")
	if not emp_id:
		return None
	return frappe.db.get_value("Employee", emp_id, "employee_name")


def _anti_spill(doc):
	for row in doc.time_logs or []:
		ft = row.from_time
		hrs = row.hours
		if not ft or not hrs or hrs <= 0:
			continue

		if isinstance(ft, str):
			ft = get_datetime(ft)

		intended_seconds = int(hrs * 3600)
		end_dt = add_to_date(ft, seconds=intended_seconds)
		if ft.date() == end_dt.date():
			continue

		# An entry ending exactly at midnight belongs to the preceding day.
		if end_dt.time().isoformat() == "00:00:00" and (end_dt.date() - ft.date()).days == 1:
			continue
		frappe.throw(
			f"Row {row.idx}: this entry crosses midnight. Correct the hours or work date.",
			title="Entry exceeds work date",
		)


def _validate_allocated_hours(doc):
	rows = [row for row in (doc.time_logs or []) if doc.employee and row.task and row.from_time]
	if not rows:
		return
	# Serialize an employee's saves so concurrent submissions cannot spend the same balance.
	frappe.db.sql("SELECT name FROM `tabEmployee` WHERE name = %s FOR UPDATE", (doc.employee,))
	allocation, usage = get_monthly_balances(doc.employee, rows, doc.name, lock=True)
	current = {}
	for row in rows:
		key = (row.task, get_datetime(row.from_time).strftime("%b %Y"))
		current[key] = current.get(key, 0) + float(row.hours or 0)
		if hasattr(row, "custom_a_hrs"):
			row.custom_a_hrs = allocation.get(key, 0)
	pm = _safe_html(_pm_name_from_parent_project(doc.parent_project) or "PM")
	for (task, month), hours in current.items():
		budget = allocation.get((task, month), 0)
		posted = usage.get((task, month), 0)
		if budget <= 0 or posted + hours > budget + 0.000001:
			task_name = frappe.db.get_value("Task", task, "subject") or task
			frappe.throw(
				f"Task <b>{_safe_html(task_name)}</b>, {_safe_html(month)}: allocated {budget:g}h, "
				f"submitted {posted:g}h, this timesheet {hours:g}h. "
				f"Please contact the PM, <b>{pm}</b>, for review.",
				title="Exceeds monthly allocation" if budget > 0 else "No monthly allocation",
			)


def _warn_missing_personnel_rates(doc):
	"""Hours on a project that tracks costs but has no personnel rate are costed at 0; only the PM can add one."""
	uncosted = {
		row.project or doc.parent_project
		for row in doc.time_logs or []
		if row.activity_type and not (row.costing_rate or row.billing_rate)
	}
	projects = sorted(
		project for project in uncosted if frappe.db.get_value("Project", project, "custom_track_costs")
	)
	if not projects:
		return
	frappe.msgprint(
		_(
			"{0} has no personnel rate on {1}, so these hours are costed at 0. Ask the PM to add one to the project's rate factor."
		).format(frappe.bold(doc.employee_name or doc.employee), ", ".join(projects)),
		title=_("No personnel rate"),
		indicator="orange",
	)


def get_submission_cutoff(month_start):
	"""Last day timesheets for the month can be submitted; allocations for it lock after it too."""
	return get_first_day(month_start, d_months=1) + timedelta(days=SUBMISSION_CUTOFF_DAY - 1)


def _validate_cutoff_on_submit(doc):
	"""Check the cutoff when a timesheet is submitted, through the approval workflow or directly.

	Once submitted, a timesheet is checked again only when its entries in months past the cutoff
	change, so one submitted on time can still be approved after the cutoff.
	"""
	previous = doc.get_doc_before_save()
	if (
		previous
		and previous.get("workflow_state") == SUBMITTED_WORKFLOW_STATE
		and get_late_entries(doc) == get_late_entries(previous)
	):
		return
	_validate_submission_cutoff(doc)


def get_late_entries(doc):
	"""The time logs in months whose cutoff has passed, counted by their values; order is ignored."""
	today = getdate(nowdate())
	return Counter(
		(
			get_datetime(row.from_time),
			get_datetime(row.to_time) if row.to_time else None,
			flt(row.hours),
			row.task or "",
			row.project or "",
			row.activity_type or "",
		)
		for row in (doc.get("time_logs") or [])
		if row.from_time and today > get_submission_cutoff(get_first_day(row.from_time))
	)


def format_cutoff(date):
	"""A cutoff date as "Dec 3, 2026"."""
	return f"{date:%b} {date.day}, {date.year}"


def _validate_submission_cutoff(doc):
	if CUTOFF_BYPASS_ROLE in frappe.get_roles():
		return
	late = get_late_months(doc)
	if not late:
		return
	month_start, cutoff = late[0]
	ask = _("Ask accountants to submit it")
	if doc.get("name") and frappe.db.exists("Timesheet", doc.name):
		# Messages keep links but not buttons; ask_accountant.js handles the link's fragment.
		ask = f'<a href="#{ASK_ACCOUNTANT_LINK}={quote(doc.name)}">{ask}</a>'
	frappe.throw(
		_("Timesheet entries for {0} were due by {1}.").format(
			f"<b>{month_start:%b %Y}</b>", f"<b>{format_cutoff(cutoff)}</b>"
		)
		+ f" {ask}.",
		title=_("Submissions cutoff"),
	)


def get_late_months(doc):
	"""Month start and cutoff of each month in the timesheet whose cutoff has passed."""
	months = sorted({get_first_day(row.from_time) for row in (doc.time_logs or []) if row.from_time})
	today = getdate(nowdate())
	cutoffs = [(month, get_submission_cutoff(month)) for month in months]
	return [(month, cutoff) for month, cutoff in cutoffs if today > cutoff]


def request_late_submission(name):
	"""Ask the accountant in a comment, with the timesheet's project manager in CC, to submit a late timesheet.

	Asking again for the same months returns the earlier comment instead of posting another."""
	doc = frappe.get_doc("Timesheet", name)
	doc.check_permission("write")
	late = get_late_months(doc)
	if not late:
		frappe.throw(_("This timesheet is not past its cutoff; submit it yourself."))
	accountants = get_users_with_role(CUTOFF_BYPASS_ROLE)
	if not accountants:
		frappe.throw(_("No one has the {0} role to submit late timesheets.").format(_(CUTOFF_BYPASS_ROLE)))
	to = [user for user in accountants if user != frappe.session.user]
	if not to:
		frappe.throw(_("No one else can submit this timesheet; you can submit it yourself."))
	pm = doc.get("custom_pm_email")
	cc = [pm] if pm and pm != frappe.session.user and pm not in to else []
	months = ", ".join(f"{month:%b %Y}" for month, _cutoff in late)
	request = _("Please submit this timesheet for {0}, after its cutoff on {1}.").format(
		months, format_cutoff(late[-1][1])
	)
	asked = [frappe.utils.get_fullname(user) for user in to + cc]
	existing = frappe.db.get_value(
		"Comment",
		{
			"reference_doctype": doc.doctype,
			"reference_name": doc.name,
			"comment_type": "Comment",
			"content": ["like", f"%{request}%"],
		},
		"name",
		order_by="creation desc",
	)
	if existing:
		return {"comment": existing, "asked": asked, "existing": True}
	content = f"<p>{' '.join(get_mention_html(user) for user in to)} {request}</p>"
	if cc:
		content += f"<p><br></p><p>{_('CC')} {' '.join(get_mention_html(user) for user in cc)}</p>"
	comment = doc.add_comment("Comment", f'<div class="ql-editor read-mode">{content}</div>')
	return {"comment": comment.name, "asked": asked, "existing": False}


def get_monthly_balances(employee, rows, name=None, lock=False):
	tasks = sorted({row.task for row in rows})
	allocated = frappe.db.sql(
		"""
		SELECT task, CONCAT(month, ' ', year) AS month, SUM(hours) AS hours
		FROM `tabMonthly Time Allocation`
		WHERE employee = %(employee)s AND task IN %(tasks)s
		GROUP BY task, month, year
		""",
		{"employee": employee, "tasks": tasks},
		as_dict=True,
	)
	allocation = {(r.task, r.month): float(r.hours or 0) for r in allocated}
	dates = [get_datetime(row.from_time) for row in rows]
	start = min(dates).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
	end = add_to_date(max(dates).replace(day=1, hour=0, minute=0, second=0, microsecond=0), months=1)
	# Sheets awaiting approval count too, so a slow approval does not free up hours.
	used = frappe.db.sql(
		"""
		SELECT tl.task, DATE_FORMAT(tl.from_time, '%%b %%Y') AS month, SUM(tl.hours) AS hours
		FROM `tabTimesheet` ts JOIN `tabTimesheet Detail` tl ON tl.parent = ts.name
		WHERE ts.employee = %(employee)s AND ts.name != %(name)s
		  AND (ts.docstatus = 1 OR (ts.docstatus = 0 AND ts.workflow_state = %(submitted)s))
		  AND tl.task IN %(tasks)s AND tl.from_time >= %(start)s AND tl.from_time < %(end)s
		GROUP BY tl.task, DATE_FORMAT(tl.from_time, '%%b %%Y')
		"""
		+ (" FOR UPDATE" if lock else ""),
		{
			"employee": employee,
			"name": name or "",
			"tasks": tasks,
			"start": start,
			"end": end,
			"submitted": SUBMITTED_WORKFLOW_STATE,
		},
		as_dict=True,
	)
	usage = {(r.task, r.month): float(r.hours or 0) for r in used}
	return allocation, usage
