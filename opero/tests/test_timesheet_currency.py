"""Timesheets log time in their project company's currency unless a customer sets one."""

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.events.timesheet import use_company_currency
from opero.patches.v0_4 import set_timesheet_currency_to_company


class TestTimesheetCurrency(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.get_doc(
			{"doctype": "Company", "name": "_Test USD Entity", "abbr": "TUE", "default_currency": "USD"}
		).db_insert()
		frappe.get_doc(
			{"doctype": "Project", "name": "PROJ-TEST-USD", "company": "_Test USD Entity"}
		).db_insert()

	def _timesheet(self, **values):
		return frappe.get_doc(
			{"doctype": "Timesheet", "parent_project": "PROJ-TEST-USD", "currency": "KES", **values}
		)

	def test_currency_follows_the_project_company(self):
		timesheet = self._timesheet(company="Opero Demo Ltd")
		use_company_currency(timesheet)
		self.assertEqual(timesheet.currency, "USD")

	def test_customer_currency_is_kept(self):
		timesheet = self._timesheet(customer="_Test Customer")
		use_company_currency(timesheet)
		self.assertEqual(timesheet.currency, "KES")

	def test_submitted_timesheet_keeps_its_currency_on_update(self):
		timesheet = self._timesheet(company="_Test USD Entity", docstatus=1)
		timesheet._action = "update_after_submit"
		use_company_currency(timesheet)
		self.assertEqual(timesheet.currency, "KES")

	def test_patch_moves_drafts_to_the_company_currency(self):
		for name, docstatus in [("TS-CUR-DRAFT", 0), ("TS-CUR-SUBMITTED", 1)]:
			self._timesheet(
				name=name, company="_Test USD Entity", exchange_rate=0, docstatus=docstatus
			).db_insert()
		set_timesheet_currency_to_company.execute()
		values = frappe.get_all(
			"Timesheet",
			filters={"name": ("in", ["TS-CUR-DRAFT", "TS-CUR-SUBMITTED"])},
			fields=["name", "currency", "exchange_rate"],
			order_by="name",
			as_list=True,
		)
		self.assertEqual(list(values), [("TS-CUR-DRAFT", "USD", 1), ("TS-CUR-SUBMITTED", "KES", 0)])
