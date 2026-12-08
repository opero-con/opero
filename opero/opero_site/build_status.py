from __future__ import annotations

import frappe
from frappe import _

from opero.opero_site.github import GithubError
from opero.opero_site.publish import _require_deploy_permission, content_repo_from_conf

# opero-content's website workflow; its run fails when the Cloudflare build fails.
# Read through the Actions API: fine-grained tokens cannot be granted Checks.
DEPLOY_WORKFLOW = "deploy.yml"
BUILDING = "Building"
LIVE = "Live"
FAILED = "Failed"


def website_status_for(run: dict | None) -> str:
	if not run or run.get("status") != "completed":
		return BUILDING
	return LIVE if run.get("conclusion") == "success" else FAILED


def refresh_build_statuses() -> None:
	"""Settle Building deploys from the website build result on GitHub."""
	rows = frappe.get_all(
		"Deploy Log",
		filters={"parent": "Deploy Center", "website_status": BUILDING},
		fields=["name", "sha", "deployed_by", "commit_url"],
	)
	if not rows:
		return
	repo = content_repo_from_conf()
	for row in rows:
		try:
			run = repo.get_workflow_run(row.sha, DEPLOY_WORKFLOW)
		except GithubError:
			frappe.log_error(title=_("Could not read website build status"))
			return
		settle_deploy(repo, row, run)


@frappe.whitelist(methods=["POST"])
def rebuild_deploy(sha: str) -> dict:
	"""Run a failed deploy's website build again and mark the deploy Building."""
	_require_deploy_permission()
	row = frappe.db.get_value(
		"Deploy Log", {"parent": "Deploy Center", "sha": sha, "website_status": FAILED}, "name"
	)
	if not row:
		frappe.throw(_("Only a deploy whose website build failed can be rebuilt."))
	repo = content_repo_from_conf()
	try:
		run = repo.get_workflow_run(sha, DEPLOY_WORKFLOW)
		if not run:
			frappe.throw(_("GitHub has no website build for this deploy."))
		repo.rerun_workflow_run(run["id"])
	except GithubError as error:
		frappe.throw(
			_(
				"GitHub refused the rebuild: {0} The content token needs Actions read and write access."
			).format(error)
		)
	frappe.db.set_value(
		"Deploy Log",
		row,
		{"website_status": BUILDING, "build_url": run.get("html_url"), "failure_reason": None},
	)
	return {"website_status": BUILDING, "build_url": run.get("html_url")}


def settle_deploy(repo, row, run: dict | None) -> None:
	status = website_status_for(run)
	if status == BUILDING:
		return
	values = {"website_status": status, "build_url": run.get("html_url")}
	if status == FAILED:
		values["failure_reason"] = failure_reason(repo, run)
	frappe.db.set_value("Deploy Log", row.name, values)
	if status == FAILED and row.deployed_by:
		notify_failed_deploy(row.deployed_by, row.sha, values["failure_reason"])


def failure_reason(repo, run: dict) -> str:
	"""Why the build failed, from its log; empty when GitHub cannot say."""
	if not run.get("id"):
		return ""
	try:
		return repo.get_run_failure(run["id"])
	except GithubError:
		return ""


def notify_failed_deploy(user: str, sha: str, reason: str = "") -> None:
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"for_user": user,
			"type": "Alert",
			"document_type": "Deploy Center",
			"document_name": "Deploy Center",
			"subject": failed_deploy_message(sha, reason),
		}
	).insert(ignore_permissions=True)


def failed_deploy_message(sha: str, reason: str = "") -> str:
	short = (sha or "")[:7]
	if reason:
		return _("Website deploy {0} failed to build: {1} The site still shows the previous version.").format(
			short, reason
		)
	return _("Website deploy {0} failed to build. The site still shows the previous version.").format(short)
