"""Drop the time of day from Task Expected Start and End, which are planned by day."""

import frappe

from opero.events.task import EXPECTED_DATES


def execute():
	for fieldname in EXPECTED_DATES:
		frappe.db.sql(
			f"UPDATE `tabTask` SET `{fieldname}` = DATE(`{fieldname}`) "
			f"WHERE `{fieldname}` IS NOT NULL AND TIME(`{fieldname}`) != '00:00:00'"
		)
