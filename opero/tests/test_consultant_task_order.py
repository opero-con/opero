from datetime import datetime
from unittest.mock import patch

import frappe
from frappe.model.naming import make_autoname
from frappe.tests.utils import FrappeTestCase

from opero.patches.v0_4 import show_consultant_task_orders_on_task


class TestConsultantTaskOrder(FrappeTestCase):
	def setUp(self):
		self.project = self._record("Project", project_name="Order " + frappe.generate_hash(length=8))
		self.other_project = self._record("Project", project_name="Other " + frappe.generate_hash(length=8))
		self.task = self._record("Task", subject="Survey", project=self.project)

	def _record(self, doctype, **values):
		doc = frappe.get_doc(
			dict(doctype=doctype, name="cto-test-" + frappe.generate_hash(length=10), **values)
		)
		doc.db_insert()
		return doc.name

	def _order(self, project):
		return frappe.get_doc(doctype="Consultant Task Order", project=project, task=self.task)

	def test_task_on_the_orders_project_is_accepted(self):
		self._order(self.project).validate()

	def test_task_from_another_project_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._order(self.other_project).validate()

	def test_numbers_restart_each_month(self):
		path = frappe.get_app_path(
			"opero", "opero", "doctype", "consultant_task_order", "consultant_task_order.json"
		)
		series = frappe.get_file_json(path)["autoname"]
		with patch("erpnext.accounts.utils.now_datetime", return_value=datetime(2098, 1, 15)):
			self.assertEqual([make_autoname(series), make_autoname(series)], ["CT-980101", "CT-980102"])
		with patch("erpnext.accounts.utils.now_datetime", return_value=datetime(2098, 2, 15)):
			self.assertEqual(make_autoname(series), "CT-980201")

	def test_task_connections_list_the_orders_once(self):
		show_consultant_task_orders_on_task.execute()
		show_consultant_task_orders_on_task.execute()
		links = [
			(link.link_doctype, link.link_fieldname)
			for link in frappe.get_meta("Task").links
			if link.link_doctype == "Consultant Task Order"
		]
		self.assertEqual(links, [("Consultant Task Order", "task")])
