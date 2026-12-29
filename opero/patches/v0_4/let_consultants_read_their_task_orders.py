"""Let consultants read the Consultant Task Orders raised for them.

Project managers create the orders, so an Employee rule limited to the creator hides
an order from its consultant. User Permissions on Employee limit each consultant to
their own orders.
"""

from __future__ import annotations

import frappe
from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype

DOCTYPE = "Consultant Task Order"


def execute():
	rule = {"parent": DOCTYPE, "role": "Employee", "permlevel": 0}
	if frappe.db.exists("Custom DocPerm", {**rule, "if_owner": 0}):
		return
	name = frappe.db.get_value("Custom DocPerm", {**rule, "if_owner": 1, "read": 1, "write": 0})
	if not name:
		return
	frappe.db.set_value("Custom DocPerm", name, "if_owner", 0)
	validate_permissions_for_doctype(DOCTYPE)
