"""List a task's Consultant Task Orders in its Connections."""

import frappe


def execute():
	if not frappe.db.exists("DocType Link", {"parent": "Task", "link_doctype": "Consultant Task Order"}):
		frappe.get_doc(
			{
				"doctype": "DocType Link",
				"parent": "Task",
				"parenttype": "Customize Form",
				"parentfield": "links",
				"group": "Links",
				"custom": 1,
				"link_doctype": "Consultant Task Order",
				"link_fieldname": "task",
			}
		).db_insert()
	frappe.clear_cache(doctype="Task")
