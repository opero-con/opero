"""Add the contract's budget unit to Project."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	create_custom_fields(
		{
			"Project": [
				{
					"fieldname": "custom_budget_unit",
					"label": "Budget Unit",
					"fieldtype": "Select",
					"options": "Hours\nDays",
					"default": "Hours",
					"insert_after": "custom_hours_summary",
					"description": "From the contract. Task Time Budgets open in this unit.",
				},
			]
		},
		update=True,
	)
	frappe.clear_cache(doctype="Project")
