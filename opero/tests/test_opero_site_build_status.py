from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.opero_site.build_status import rebuild_deploy, refresh_build_statuses, website_status_for
from opero.opero_site.github import ContentRepo, GithubError
from opero.opero_site.publish import record_deploy


class _FakeActionsRepo:
	def __init__(self, runs=None, error=False):
		self.runs = runs or {}
		self.error = error
		self.asked = []
		self.reruns = []

	def get_workflow_run(self, sha, name):
		self.asked.append((sha, name))
		if self.error:
			raise GithubError("GitHub GET failed (403).")
		return self.runs.get(sha)

	def rerun_workflow_run(self, run_id):
		self.reruns.append(run_id)


class TestOperoSiteBuildStatus(FrappeTestCase):
	def setUp(self):
		doc = frappe.get_single("Deploy Center")
		doc.set("deploy_log", [])
		doc.save(ignore_permissions=True)
		frappe.db.delete("Notification Log", {"document_type": "Deploy Center"})
		# Other installed apps act on every new Notification Log; keep them out of these tests.
		hooks = {key: value for key, value in frappe.get_doc_hooks().items() if key != "Notification Log"}
		patcher = patch("frappe.get_doc_hooks", return_value=hooks)
		patcher.start()
		self.addCleanup(patcher.stop)

	def deploy(self, sha):
		record_deploy(
			f"https://github.com/opero-con/opero-content/commit/{sha}", sha, [("content/a.md", "a")]
		)

	def refresh(self, repo):
		with patch("opero.opero_site.build_status.content_repo_from_conf", return_value=repo):
			refresh_build_statuses()
		return {row.sha: row for row in frappe.get_single("Deploy Center").deploy_log}

	def test_website_status_follows_the_deploy_workflow(self):
		self.assertEqual(website_status_for(None), "Building")
		self.assertEqual(website_status_for({"status": "in_progress"}), "Building")
		self.assertEqual(website_status_for({"status": "completed", "conclusion": "success"}), "Live")
		self.assertEqual(website_status_for({"status": "completed", "conclusion": "failure"}), "Failed")
		self.assertEqual(website_status_for({"status": "completed", "conclusion": "cancelled"}), "Failed")

	def test_new_deploys_start_building_and_older_rows_keep_their_status(self):
		self.deploy("aaa")
		self.refresh(
			_FakeActionsRepo({"aaa": {"status": "completed", "conclusion": "success", "html_url": "u"}})
		)
		self.deploy("bbb")
		rows = frappe.get_single("Deploy Center").deploy_log
		self.assertEqual(
			[(row.sha, row.website_status) for row in rows], [("bbb", "Building"), ("aaa", "Live")]
		)
		self.assertEqual(rows[1].build_url, "u")

	def test_failed_build_is_recorded_and_the_deployer_is_alerted(self):
		self.deploy("bad")
		self.deploy("good")
		self.deploy("slow")
		repo = _FakeActionsRepo(
			{
				"bad": {
					"status": "completed",
					"conclusion": "failure",
					"html_url": "https://github.com/run/1",
				},
				"good": {
					"status": "completed",
					"conclusion": "success",
					"html_url": "https://github.com/run/2",
				},
				"slow": {"status": "in_progress"},
			}
		)
		rows = self.refresh(repo)
		self.assertEqual(rows["bad"].website_status, "Failed")
		self.assertEqual(rows["bad"].build_url, "https://github.com/run/1")
		self.assertEqual(rows["good"].website_status, "Live")
		self.assertEqual(rows["slow"].website_status, "Building")
		self.assertEqual({name for _sha, name in repo.asked}, {"deploy.yml"})
		alerts = frappe.get_all(
			"Notification Log", filters={"document_type": "Deploy Center"}, pluck="subject"
		)
		self.assertEqual(len(alerts), 1)
		self.assertIn("bad", alerts[0])

		self.refresh(repo)
		self.assertEqual(frappe.db.count("Notification Log", {"document_type": "Deploy Center"}), 1)
		self.assertEqual([sha for sha, _name in repo.asked[3:]], ["slow"])

	def test_deploy_workflow_run_is_read_through_the_actions_api(self):
		calls = []

		def transport(method, url, json=None):
			calls.append((method, url))
			return {"workflow_runs": [{"status": "completed", "conclusion": "success"}]}

		repo = ContentRepo("token", "opero-con/opero-content", transport=transport)
		self.assertEqual(repo.get_workflow_run("abc", "deploy.yml")["conclusion"], "success")
		self.assertEqual(
			calls,
			[
				(
					"GET",
					"https://api.github.com/repos/opero-con/opero-content/actions/workflows/deploy.yml/runs?head_sha=abc",
				)
			],
		)
		self.assertIsNone(
			ContentRepo("t", "r", transport=lambda *a, **k: {}).get_workflow_run("abc", "deploy.yml")
		)

	def test_github_errors_leave_deploys_building(self):
		self.deploy("aaa")
		with patch("opero.opero_site.build_status.frappe.log_error") as log_error:
			rows = self.refresh(_FakeActionsRepo(error=True))
		self.assertEqual(rows["aaa"].website_status, "Building")
		log_error.assert_called_once()

	def rebuild(self, repo, sha):
		with patch("opero.opero_site.build_status.content_repo_from_conf", return_value=repo):
			return rebuild_deploy(sha)

	def test_rebuild_reruns_a_failed_build_and_marks_it_building(self):
		self.deploy("bad")
		frappe.db.set_value("Deploy Log", {"sha": "bad"}, "website_status", "Failed")
		repo = _FakeActionsRepo(
			{"bad": {"id": 42, "status": "completed", "html_url": "https://github.com/run/42"}}
		)
		self.assertEqual(self.rebuild(repo, "bad")["website_status"], "Building")
		self.assertEqual(repo.reruns, [42])
		row = frappe.db.get_value("Deploy Log", {"sha": "bad"}, ["website_status", "build_url"], as_dict=True)
		self.assertEqual((row.website_status, row.build_url), ("Building", "https://github.com/run/42"))

	def test_rebuild_refuses_deploys_that_did_not_fail(self):
		self.deploy("aaa")
		repo = _FakeActionsRepo({"aaa": {"id": 7}})
		with self.assertRaisesRegex(frappe.ValidationError, "Only a deploy whose website build failed"):
			self.rebuild(repo, "aaa")
		self.assertEqual(repo.reruns, [])

	def test_rebuild_names_the_missing_token_permission(self):
		self.deploy("bad")
		frappe.db.set_value("Deploy Log", {"sha": "bad"}, "website_status", "Failed")
		with self.assertRaisesRegex(frappe.ValidationError, "Actions read and write"):
			self.rebuild(_FakeActionsRepo(error=True), "bad")
		self.assertEqual(frappe.db.get_value("Deploy Log", {"sha": "bad"}, "website_status"), "Failed")

	def test_nothing_building_needs_no_github_token(self):
		self.deploy("aaa")
		frappe.db.set_value("Deploy Log", {"sha": "aaa"}, "website_status", "Live")
		with patch("opero.opero_site.build_status.content_repo_from_conf") as repo:
			refresh_build_statuses()
		repo.assert_not_called()
