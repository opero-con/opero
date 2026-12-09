"""Opero groups Approvals and Site Content in the Desk sidebar."""

import json
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from opero import boot, workspace_sidebar
from opero.patches.v0_4 import (
	hide_frappe_website_workspace,
	nest_opero_workspaces,
	reload_approvals_workspace_for_leave_applications,
	remove_flow_hub,
)


class TestOperoWorkspaces(FrappeTestCase):
	def test_opero_is_the_parent_of_approvals_and_site_content(self):
		opero = frappe.get_doc("Workspace", "Opero")
		self.assertEqual(opero.parent_page, "")
		self.assertEqual(opero.module, "Opero")
		self.assertEqual({row.role for row in opero.roles}, {"Desk User", "System Manager"})
		children = frappe.get_all("Workspace", filters={"parent_page": "Opero", "public": 1}, pluck="name")
		self.assertEqual(set(children), {"Approvals", "Site Content"})
		self.assertFalse(frappe.db.exists("Workspace", "Opero Website"))
		self.assertFalse(frappe.db.exists("Workspace", "ToDo Hub"))

	def test_approvals_filter_each_queue_to_the_current_pm(self):
		doc = frappe.get_doc("Workspace", "Approvals")
		self.assertEqual({row.role for row in doc.roles}, {"Desk User", "System Manager"})
		queues = {row.label: row for row in doc.shortcuts if row.format == "{} to approve"}
		expected = {
			"Timesheets": ("Timesheet", "Submitted", "custom_pm_email"),
			"Cash Advances": ("Cash Advance-Reimbursable Form", "Pending PM's Approval", "pm_email"),
			"Consultant Task Orders": ("Consultant Task Order", "Open", "pm_email"),
			"Travel Requests": ("Travel Request", "Pending PM's Approval", "custom_pm_email"),
		}
		expected["Leave Applications"] = ("Leave Application", "Open", "leave_approver")
		self.assertEqual(set(queues), set(expected))
		widths = {
			block["data"]["shortcut_name"]: block["data"]["col"]
			for block in json.loads(doc.content)
			if block["type"] == "shortcut"
		}
		# Three per row, so "N to approve" is not truncated.
		self.assertEqual({widths[label] for label in expected}, {4})
		for label, (doctype, state, pm_field) in expected.items():
			row = queues[label]
			self.assertEqual(row.link_to, doctype)
			if frappe.db.exists("DocType", doctype):
				self.assertTrue(frappe.get_meta(doctype).has_field(pm_field), doctype)
			state_field = "status" if doctype == "Leave Application" else "workflow_state"
			self.assertIn(f'["{doctype}","{state_field}","=","{state}"]', row.stats_filter)
			self.assertIn(f'["{doctype}","{pm_field}","=",frappe.session.user]', row.stats_filter)

	def test_approvals_keeps_the_todo_hub_reports(self):
		doc = frappe.get_doc("Workspace", "Approvals")
		shortcuts = {row.label: row.link_to for row in doc.shortcuts}
		self.assertNotIn("Flow Hub", shortcuts)
		self.assertFalse(frappe.db.exists("Page", "flow-hub"))
		self.assertFalse(frappe.db.exists("Page", "opero-flow-hub"))
		self.assertEqual(shortcuts["My ToDos"], "ToDo Explorer")
		reports = [row.link_to for row in doc.links if row.link_type == "Report"]
		self.assertEqual(
			reports,
			[
				"ToDo Explorer",
				"ToDo Created vs Closed",
				"ToDo Assignee Load and Risk",
				"ToDo In Progress Aging",
			],
		)
		shortcut_blocks = [
			b["data"]["shortcut_name"] for b in json.loads(doc.content) if b["type"] == "shortcut"
		]
		self.assertEqual(shortcut_blocks, [row.label for row in doc.shortcuts])

	def test_patch_keeps_old_workspace_when_replacement_is_missing(self):
		with (
			patch.object(nest_opero_workspaces.frappe.db, "exists", return_value=False),
			patch.object(nest_opero_workspaces.frappe, "delete_doc") as delete_doc,
			self.assertRaises(frappe.ValidationError),
		):
			nest_opero_workspaces.execute()
		delete_doc.assert_not_called()

	def test_hidden_workspaces_show_only_to_system_and_workspace_managers(self):
		self.assertIn("opero.workspace_sidebar.apply_workspace_filter", frappe.get_hooks("before_request"))
		workspace_sidebar.apply_workspace_filter()
		hide_frappe_website_workspace.execute()
		self.assertEqual(frappe.db.get_value("Workspace", "Website", "is_hidden"), 1)
		self.assertIn("Website", self._sidebar_for(["System Manager", "Workspace Manager"]))
		for roles in (["Website Manager"], ["Website Manager", "Workspace Manager"], ["System Manager"]):
			with self.subTest(roles=roles):
				pages = self._sidebar_for(roles)
				self.assertNotIn("Website", pages)
				self.assertIn("Site Content", pages)

	def test_boot_drops_hidden_workspaces_from_search_and_breadcrumbs(self):
		bootinfo = frappe._dict(
			workspaces={
				"pages": [
					frappe._dict(name="Website", public=1, is_hidden=1),
					frappe._dict(name="Site Content", public=1, is_hidden=0),
					frappe._dict(name="Mine", public=0, is_hidden=1, for_user="someone@example.com"),
				]
			}
		)
		with self.set_user(self._user(["Workspace Manager"])):
			boot.boot_session(bootinfo)
		self.assertEqual([page.name for page in bootinfo.workspaces["pages"]], ["Site Content", "Mine"])

	def _user(self, roles):
		return (
			frappe.get_doc(
				doctype="User",
				email=f"workspace-{frappe.generate_hash(length=8)}@example.com",
				first_name="Workspace test",
				send_welcome_email=0,
				roles=[{"role": role} for role in roles],
			)
			.insert(ignore_permissions=True)
			.name
		)

	def _sidebar_for(self, roles):
		with self.set_user(self._user(roles)):
			from frappe.desk import desktop

			frappe.local.request_cache.clear()
			return [page.name for page in desktop.get_workspaces()["pages"]]

	def test_leave_shortcut_sync_replaces_an_equal_or_newer_saved_workspace(self):
		definition = json.loads(
			Path(
				frappe.get_app_path("opero", "opero", "workspace", "approvals", "approvals.json")
			).read_text()
		)
		with self.set_user("Administrator"):
			for timestamp in (definition["modified"], "2099-01-01 00:00:00"):
				with self.subTest(modified=timestamp):
					frappe.db.savepoint("approvals_workspace_sync")
					try:
						doc = frappe.get_doc("Workspace", "Approvals")
						blocks = [
							block
							for block in json.loads(doc.content)
							if block["data"].get("shortcut_name") != "Leave Applications"
						]
						frappe.db.delete(
							"Workspace Shortcut", {"parent": "Approvals", "label": "Leave Applications"}
						)
						frappe.db.set_value(
							"Workspace",
							"Approvals",
							{"content": json.dumps(blocks), "modified": timestamp},
							update_modified=False,
						)
						reload_approvals_workspace_for_leave_applications.execute()
						reload_approvals_workspace_for_leave_applications.execute()
						synced = frappe.get_doc("Workspace", "Approvals")
						self.assertEqual(
							[row.label for row in synced.shortcuts].count("Leave Applications"), 1
						)
						self.assertTrue(
							any(
								block["data"].get("shortcut_name") == "Leave Applications"
								for block in json.loads(synced.content)
							)
						)
					finally:
						frappe.db.rollback(save_point="approvals_workspace_sync")
						frappe.clear_cache(doctype="Workspace")

	def test_flow_hub_retirement_cleans_custom_links_without_deleting_todos(self):
		with self.set_user("Administrator"):
			frappe.db.savepoint("flow_hub_retirement")
			try:
				for name in ("flow-hub", "opero-flow-hub"):
					if not frappe.db.exists("Page", name):
						page = frappe.get_doc(
							{
								"doctype": "Page",
								"page_name": name,
								"title": "Retirement test",
								"module": "Opero",
								"standard": "No",
							}
						)
						page.flags.ignore_validate = True
						page.flags.do_not_update_json = True
						page.insert(ignore_permissions=True)
				workspace = frappe.get_doc(
					{
						"doctype": "Workspace",
						"title": "Flow retirement test",
						"label": "Flow retirement test",
						"public": 0,
						"content": json.dumps(
							[
								{"type": "shortcut", "data": {"shortcut_name": "Old hub", "col": 4}},
								{"type": "shortcut", "data": {"shortcut_name": "ToDos", "col": 4}},
							]
						),
						"shortcuts": [
							{"type": "Page", "label": "Old hub", "link_to": "flow-hub"},
							{"type": "DocType", "label": "ToDos", "link_to": "ToDo"},
						],
						"links": [
							{
								"type": "Link",
								"label": "Old hub page",
								"link_type": "Page",
								"link_to": "opero-flow-hub",
							}
						],
					}
				).insert(ignore_permissions=True)
				before = frappe.db.count("ToDo")
				remove_flow_hub.execute()
				remove_flow_hub.execute()
				self.assertEqual(frappe.db.count("ToDo"), before)
				workspace.reload()
				self.assertEqual([row.label for row in workspace.shortcuts], ["ToDos"])
				self.assertEqual(
					[block["data"]["shortcut_name"] for block in json.loads(workspace.content)], ["ToDos"]
				)
				self.assertFalse(workspace.links)
				self.assertFalse(frappe.db.exists("Page", "flow-hub"))
				self.assertFalse(frappe.db.exists("Page", "opero-flow-hub"))
				self.assertEqual(frappe.get_doc("Workspace", "Approvals").parent_page, "Opero")
			finally:
				frappe.db.rollback(save_point="flow_hub_retirement")
				frappe.clear_cache()

	def test_legacy_workspace_setup_does_not_recreate_flow_hub(self):
		from opero.patches.v0_0 import slim_todo_hub_workspace

		with self.set_user("Administrator"):
			workspace = frappe.get_doc(
				{
					"doctype": "Workspace",
					"title": "ToDo migration test",
					"label": "ToDo migration test",
					"public": 0,
					"content": "[]",
				}
			).insert(ignore_permissions=True)
			with patch.object(slim_todo_hub_workspace, "WORKSPACE_NAME", workspace.name):
				slim_todo_hub_workspace.execute()
			workspace.reload()
			self.assertEqual([row.label for row in workspace.shortcuts], ["New ToDo", "My ToDos"])
			self.assertEqual(
				[
					block["data"]["shortcut_name"]
					for block in json.loads(workspace.content)
					if block["type"] == "shortcut"
				],
				["New ToDo", "My ToDos"],
			)
