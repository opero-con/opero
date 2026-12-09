"""Month links in saved reports opened Task Time Distribution Report, which no longer exists.

They now open TTD Summary with the same person, month and year, like the Resource Planner reports.
"""

import frappe

OLD_LINK = "/query-report/Task Time Distribution Report?"
NEW_LINK = "/query-report/TTD Summary?"


def execute():
	frappe.db.sql(
		"UPDATE `tabReport` SET query = REPLACE(query, %s, %s) WHERE query LIKE %s",
		(OLD_LINK, NEW_LINK, f"%{OLD_LINK}%"),
	)
