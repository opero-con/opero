import json
from pathlib import Path

import frappe
from frappe.tests.utils import FrappeTestCase

from opero import install
from opero.entity import active_project_scopes
from opero.patches.v0_2 import add_travel_request_custom_fields


class TestInstall(FrappeTestCase):
	def test_after_install_creates_project_scope_columns(self):
		install.after_install()
		for doctype, scope in active_project_scopes().items():
			if not scope.via:
				self.assertTrue(
					frappe.db.has_column(doctype, scope.project_field), f"{doctype}.{scope.project_field}"
				)

	def test_travel_request_fields_link_to_existing_doctypes(self):
		payload = Path(add_travel_request_custom_fields.__file__).with_name(
			"travel_request_custom_fields.json"
		)
		for field in json.loads(payload.read_text()):
			if field["fieldtype"] in ("Link", "Table"):
				self.assertTrue(frappe.db.exists("DocType", field["options"]), field["fieldname"])
