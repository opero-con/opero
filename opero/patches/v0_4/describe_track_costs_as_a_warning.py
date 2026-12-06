"""Track costs now only decides the missing-rate warning; every time log has its project's rate factor."""

import frappe

from opero.patches.v0_4.make_rate_factors_project_owned import DESCRIPTION


def execute():
	if frappe.db.exists("Custom Field", "Project-custom_track_costs"):
		frappe.db.set_value("Custom Field", "Project-custom_track_costs", "description", DESCRIPTION)
		frappe.clear_cache(doctype="Project")
