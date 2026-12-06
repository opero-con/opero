"""Draft timesheets without a customer took the site default currency, not their project company's."""

import frappe


def execute():
	frappe.db.sql(
		"""
		UPDATE `tabTimesheet` timesheet
		JOIN `tabCompany` company ON company.name = timesheet.company
		SET timesheet.currency = company.default_currency, timesheet.exchange_rate = 1
		WHERE timesheet.docstatus = 0
			AND IFNULL(timesheet.customer, '') = ''
			AND IFNULL(company.default_currency, '') != ''
			AND IFNULL(timesheet.currency, '') != company.default_currency
		"""
	)
