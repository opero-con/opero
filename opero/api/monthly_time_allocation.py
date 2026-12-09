"""Monthly Time Allocation form ribbon and Task grid."""

import frappe
from frappe.utils import sbool

from opero.opero.doctype.monthly_time_allocation import monthly_time_allocation


@frappe.whitelist()
def get_allocation_grid(task):
	frappe.get_doc("Task", task).check_permission("read")
	return monthly_time_allocation.get_allocation_grid(task)


@frappe.whitelist()
def get_capacity(employee, month, year, task=None, name=None):
	frappe.has_permission("Monthly Time Allocation", "read", throw=True)
	month_start = monthly_time_allocation.get_month_start(month, year)
	result = {**monthly_time_allocation.get_capacity(employee, month_start, exclude=name), "same_task": []}
	if result["available"] is None:
		result["capacity_issue"] = monthly_time_allocation.get_capacity_issue(employee, month_start)
	if task:
		exclude = {"name": ("!=", name)} if name else {}
		result.update(
			same_task=monthly_time_allocation.get_same_task_allocations(
				task, employee, month_start, exclude=name
			),
			budget=monthly_time_allocation.get_budget(task, employee),
			task_subject=frappe.db.get_value("Task", task, "subject"),
			task_allocated=monthly_time_allocation.get_allocated_hours(
				task=task, employee=employee, **exclude
			),
		)
	return result


@frappe.whitelist()
def get_distribution(task, employee, include_past=False):
	frappe.get_doc("Task", task).check_permission("read")
	return monthly_time_allocation.get_distribution(task, employee, include_past=sbool(include_past))


@frappe.whitelist(methods=["POST"])
def create_distribution(task, employee, rows):
	frappe.get_doc("Task", task).check_permission("read")
	return monthly_time_allocation.create_distribution(task, employee, frappe.parse_json(rows))


@frappe.whitelist()
def get_month_allocation(task, employee, month_start):
	frappe.get_doc("Task", task).check_permission("read")
	doc = monthly_time_allocation.get_month_allocation(task, employee, frappe.utils.getdate(month_start))
	return {"name": None if doc.is_new() else doc.name, "hours": doc.hours, "deliverables": doc.deliverables}


@frappe.whitelist(methods=["POST"])
def set_allocation(task, employee, month_start, hours, deliverables=None):
	frappe.get_doc("Task", task).check_permission("read")
	return monthly_time_allocation.set_allocation(task, employee, month_start, hours, deliverables)


@frappe.whitelist(methods=["POST"])
def free_unused_hours(name):
	doc = frappe.get_doc("Monthly Time Allocation", name)
	before = doc.hours
	doc.free_unused_hours()
	return {"month": doc.month_label, "hours": doc.hours, "freed": before - doc.hours}
