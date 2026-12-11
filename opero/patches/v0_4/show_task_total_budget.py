"""Show the Task's Expected Time as Total Budget, the Time Budget total, in place of the removed Total Allocated, and label Logged Hours as Used (Approved)."""

import json

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

OLD = "custom_total_allocated"
# Total Allocated's column, and the columns its earlier names and the removed Total Allocated Days left behind.
DEAD_COLUMNS = ("custom_total_allocated", "custom_total_hours", "custom_total_days")
FIELD = "expected_time"
FIELD_ORDER = "Task-main-field_order"
USED_LABEL = "Used (Approved)"
PROPERTIES = {"hidden": ("0", "Check"), "read_only": ("1", "Check"), "label": ("Total Budget", "Data")}


def execute():
	for property_name, (value, property_type) in PROPERTIES.items():
		setter = f"Task-{FIELD}-{property_name}"
		if frappe.db.exists("Property Setter", setter):
			frappe.db.set_value("Property Setter", setter, "value", value)
		else:
			make_property_setter(
				"Task", FIELD, property_name, value, property_type, validate_fields_for_doctype=False
			)
	if frappe.db.exists("Property Setter", "Task-actual_time-label"):
		frappe.db.set_value("Property Setter", "Task-actual_time-label", "value", USED_LABEL)
	else:
		make_property_setter(
			"Task", "actual_time", "label", USED_LABEL, "Data", validate_fields_for_doctype=False
		)
	if frappe.db.exists("Custom Field", f"Task-{OLD}"):
		take_old_place()
		frappe.delete_doc("Custom Field", f"Task-{OLD}", force=True, ignore_permissions=True)
	fill_total_budget()
	drop_dead_columns()
	frappe.clear_cache(doctype="Task")


def take_old_place():
	frappe.db.set_value("Custom Field", {"dt": "Task", "insert_after": OLD}, "insert_after", FIELD)
	if not frappe.db.exists("Property Setter", FIELD_ORDER):
		return
	order = json.loads(frappe.db.get_value("Property Setter", FIELD_ORDER, "value"))
	if OLD not in order:
		return
	order = [FIELD if field == OLD else field for field in order if field != FIELD]
	frappe.db.set_value("Property Setter", FIELD_ORDER, "value", json.dumps(order))


def fill_total_budget():
	frappe.db.sql(
		"""
		UPDATE `tabTask` task
		LEFT JOIN (
			SELECT parent, SUM(hours) AS hours FROM `tabTask Time Budget`
			WHERE parenttype = 'Task' AND parentfield = 'custom_budget'
			GROUP BY parent
		) budget ON budget.parent = task.name
		SET task.expected_time = COALESCE(budget.hours, 0)
		"""
	)


def drop_dead_columns():
	for column in DEAD_COLUMNS:
		if frappe.db.has_column("Task", column) and not frappe.db.exists(
			"Custom Field", {"dt": "Task", "fieldname": column}
		):
			frappe.db.sql_ddl(f"ALTER TABLE `tabTask` DROP COLUMN `{column}`")
