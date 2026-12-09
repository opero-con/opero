"""Monthly Time Allocations are no longer submitted: one record per task, person and month, edited in place.

Cancelled records and drafts of an already allocated month are removed. Any other draft is removed
after its project manager gets a ToDo with its hours and Deliverables. Months with several records
are merged into the earliest one. Saved reports that read submitted allocations read all of them.
"""

import json
import re

import frappe
from frappe.utils import flt

from opero.events.project import get_project_manager

DOCTYPE = "Monthly Time Allocation"
TABLE = f"`tab{DOCTYPE}`"
ALIAS = re.compile(r"`tab([^`]+)`\s+(?:AS\s+)?(\w+)\b", re.IGNORECASE)
FROM_TABLE = re.compile(r"FROM\s+`tab([^`]+)`", re.IGNORECASE)
SUBMITTED = re.compile(r"\b(?:(\w+)\.)?docstatus\s*=\s*1\b", re.IGNORECASE)
GROUP = ("task", "employee", "month_start")


def execute():
	frappe.db.delete(DOCTYPE, {"docstatus": 2})
	remove_drafts()
	merge_months()
	frappe.db.sql(f"UPDATE {TABLE} SET docstatus = 0 WHERE docstatus = 1")
	read_all_allocations_in_reports()


def remove_drafts():
	submitted = {tuple(row) for row in frappe.get_all(DOCTYPE, {"docstatus": 1}, GROUP, as_list=True)}
	for draft in frappe.get_all(
		DOCTYPE,
		{"docstatus": 0},
		["name", "project", "personnel_name", "month", "year", "hours", "deliverables", "owner", *GROUP],
	):
		if tuple(draft[field] for field in GROUP) not in submitted:
			assign_draft_review(draft)
		frappe.db.delete(DOCTYPE, {"name": draft.name})


def assign_draft_review(draft):
	"""Give the project manager the draft's figures, since the draft itself is removed."""
	deliverables = f" Deliverables: {draft.deliverables}" if draft.deliverables else ""
	frappe.get_doc(
		{
			"doctype": "ToDo",
			"custom_assignees": [{"user": get_project_manager(draft.project).custom_pm_email or draft.owner}],
			"reference_type": "Task",
			"reference_name": draft.task,
			"description": (
				f"A draft Monthly Time Allocation was never submitted and has been removed: "
				f"{draft.personnel_name or draft.employee}, {draft.month} {draft.year}, {flt(draft.hours):g}h."
				f"{deliverables} Enter it on the task's Time Budget if it is still needed."
			),
		}
	).insert(ignore_permissions=True)


def merge_months():
	"""Fold each month's extra records into its earliest one, keeping the total and all Deliverables."""
	rows = frappe.get_all(
		DOCTYPE, {"docstatus": 1}, ["name", "hours", "deliverables", *GROUP], order_by="creation"
	)
	months = {}
	for row in rows:
		months.setdefault(tuple(row[field] for field in GROUP), []).append(row)
	for keep, *extra in (records for records in months.values() if len(records) > 1):
		records = [keep, *extra]
		deliverables = list(
			dict.fromkeys(row.deliverables.strip() for row in records if (row.deliverables or "").strip())
		)
		frappe.db.set_value(
			DOCTYPE,
			keep.name,
			{"hours": sum(flt(row.hours) for row in records), "deliverables": "\n\n".join(deliverables)},
			update_modified=False,
		)
		frappe.db.delete(DOCTYPE, {"name": ("in", [row.name for row in extra])})
		frappe.get_doc(DOCTYPE, keep.name).add_comment(
			"Comment", f"Merged {', '.join(row.name for row in extra)} into this allocation."
		)


def read_all_allocations_in_reports():
	builders = frappe.get_all(
		"Report", {"ref_doctype": DOCTYPE, "report_type": "Report Builder"}, ["name", "json"]
	)
	for report in builders:
		settings = json.loads(report.json or "{}")
		filters = [row for row in settings.get("filters", []) if row[1] != "docstatus"]
		if filters != settings.get("filters", []):
			settings["filters"] = filters
			frappe.db.set_value("Report", report.name, "json", json.dumps(settings), update_modified=False)
	for name, query in frappe.get_all(
		"Report", {"query": ("like", f"%{TABLE}%")}, ["name", "query"], as_list=True
	):
		rewritten = include_unsubmitted_allocations(query)
		if rewritten != query:
			frappe.db.set_value("Report", name, "query", rewritten, update_modified=False)


def include_unsubmitted_allocations(query):
	"""Turn `docstatus = 1` into `docstatus < 2` where it filters Monthly Time Allocation."""
	parts, last = [], 0
	for match in SUBMITTED.finditer(query):
		if get_filtered_table(query[: match.start()], match.group(1)) == DOCTYPE:
			alias = f"{match.group(1)}." if match.group(1) else ""
			parts += [query[last : match.start()], f"{alias}docstatus < 2"]
			last = match.end()
	return "".join([*parts, query[last:]])


def get_filtered_table(before, alias):
	"""The table an alias was last bound to before the condition, or the last FROM table without one."""
	if alias:
		tables = [match.group(1) for match in ALIAS.finditer(before) if match.group(2) == alias]
	else:
		tables = [match.group(1) for match in FROM_TABLE.finditer(before)]
	return tables[-1] if tables else None
