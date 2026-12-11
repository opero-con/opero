"""Publish Opero Site DocTypes into opero-content Markdown."""

import base64
import io
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from PIL import Image, ImageDraw

from opero.opero_site.github import ContentRepo, GithubError, changed_files, deleted_managed_files
from opero.opero_site.load import load_files
from opero.opero_site.markdown import (
	media_references,
	parse_frontmatter,
	preserve_unmanaged_frontmatter,
	to_markdown,
)
from opero.opero_site.media import export_markdown_media, export_planned_media, git_blob_sha
from opero.opero_site.publish import (
	clear_pending_cache,
	collect_content_files,
	collect_content_plan,
	content_diff,
	content_label_for,
	desk_pending_entries,
	notify_pending_website_changes,
	pending_entries,
	pending_push_for_doc,
	planned_content_changes,
	preview_pending,
	record_deploy,
	settle_publish_statuses,
)
from opero.tests.test_opero_site_load import HOME_MD, PRIVACY_MD, SETTINGS_MD, TEAM_MD
from opero.tests.website_employee import clear_website_test_employees, make_website_employee

HOME_WITH_TEAM_AND_PARTNERS = """---
hero:
  eyebrow: Scaling WASH
  title: From idea to lasting WASH impact.
  description: Practical support for WASH enterprises.
  image: /media/homepage/opero-wash-hub.jpg
  imageAlt: Aerial view of WASH work
about:
  title: Practical WASH solutions
  paragraphs:
    - Opero is a Kenyan WASH firm.
ourWork:
  homepageSummary: To solve WASH challenges.
  pageIntroduction: "To solve WASH challenges, we bring together core expertise in:"
  expertise:
    - title: Market research
      description: Local market realities.
  image: /media/homepage/our-work.jpg
  imageAlt: Opero WASH work in practice
  pageConclusion: Our work is grounded in real operating conditions.
impacts:
  - value: "6"
    label: WASH technologies designed
partners:
  - name: Hidden Partner
    active: false
    order: 1
  - name: Practica Foundation
    url: https://www.practica.org
    active: true
    order: 20
team:
  - name: Ignored Homepage Team
    role: Should not be imported
---
"""

PUBLICATION_WITH_YAML_NOISE = """---
title: January 2025 Update
publishedAt: 2025-01-30T00:00:00Z
type: Newsletter
topics:
  - Company update
summary: "A recap of Opero's late-2024 work."
featured: true
fileUrl: /downloads/january-2025-update.pdf
year: "2025"
draft: false
body:
  - heading: What we learned
    paragraphs:
      - First paragraph.
      - Second paragraph.
---
"""


class TestOperoSitePublish(FrappeTestCase):
	def setUp(self):
		frappe.db.delete("Publication")
		clear_website_test_employees()
		frappe.db.set_value(
			"Employee", {"slug": ["is", "set"]}, {"show_on_website": 0, "website_status": "Draft"}
		)
		frappe.db.delete("Stakeholder")
		frappe.db.delete("Stakeholder Website Listing")
		clear_pending_cache()
		for name in ("Home Page", "Privacy policy", "Site Settings"):
			frappe.db.set_value(name, name, "status", "Published", update_modified=False)
		publisher = frappe.get_single("Deploy Center")
		publisher.set("deploy_log", [])
		publisher.save(ignore_permissions=True)

	def test_pending_entries_marks_deletes(self):
		self.assertEqual(
			pending_entries(
				[
					("content/team/anita-onyango.md", "---\nname: Anita\n---\n"),
					("content/publications/old-update.md", None),
				]
			),
			[
				{
					"path": "content/team/anita-onyango.md",
					"action": "update",
					"title": "Anita Onyango",
					"group": "Team",
					"doctype": None,
					"docname": None,
					"is_single": False,
					"website_status": "",
				},
				{
					"path": "content/publications/old-update.md",
					"action": "delete",
					"title": "Old Update",
					"group": "Publications",
					"doctype": None,
					"docname": None,
					"is_single": False,
					"website_status": "",
				},
			],
		)

	def test_pending_push_for_publication_statuses(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Pending Push",
				"slug": "pending-push",
				"publication_type": "Newsletter",
				"published_on": "2025-01-01",
				"summary": "Summary",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(
			pending_push_for_doc(doc),
			[{"path": "content/publications/pending-push.md", "action": "update"}],
		)
		doc.db_set("status", "Published")
		doc.show_on_website = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(
			pending_push_for_doc(doc),
			[{"path": "content/publications/pending-push.md", "action": "delete"}],
		)

	def test_notify_pushes_pending_cache_for_preview(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Cached Pending",
				"slug": "cached-pending",
				"publication_type": "Newsletter",
				"published_on": "2025-01-01",
				"summary": "Summary",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		notify_pending_website_changes(doc, "on_update")
		expected = {
			"path": "content/publications/cached-pending.md",
			"action": "update",
			"title": "Cached Pending",
			"group": "Publications",
			"doctype": "Publication",
			"docname": doc.name,
			"is_single": False,
			"website_status": "To publish",
		}
		self.assertIn(expected, desk_pending_entries())
		payload = preview_pending()
		self.assertIn(expected, payload["files"])

	def test_draft_publication_does_not_push_pending(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Still Draft",
				"slug": "still-draft",
				"publication_type": "Newsletter",
				"published_on": "2025-01-01",
				"summary": "Summary",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(pending_push_for_doc(doc), [])
		notify_pending_website_changes(doc, "after_insert")
		self.assertEqual(desk_pending_entries(), [])

	def test_record_deploy_keeps_last_ten_newest_first(self):
		for index in range(12):
			record_deploy(
				f"https://github.com/opero-con/opero-content/commit/{index}",
				str(index),
				[(f"content/team/{index}.md", "body")],
			)
		rows = frappe.get_single("Deploy Center").deploy_log
		self.assertEqual(len(rows), 10)
		self.assertEqual(rows[0].sha, "11")
		self.assertEqual(rows[0].commit_url, "https://github.com/opero-con/opero-content/commit/11")
		self.assertEqual(rows[-1].sha, "2")
		self.assertEqual(rows[0].file_count, 1)

	def test_markdown_wraps_frontmatter(self):
		text = to_markdown({"name": "Anita Onyango", "active": True, "order": 10})
		self.assertTrue(text.startswith("---\n"))
		self.assertTrue(text.endswith("---\n"))
		self.assertIn("name: Anita Onyango", text)
		self.assertIn("active: true", text)

	def test_markdown_keeps_long_media_paths_on_one_line(self):
		path = "/media/publications/Delegated Management in Practice- Lessons from KIWASCO\u2019s Master Operators Report 27.07.26  (1).pdf"
		text = to_markdown({"slug": "dmm", "fileUrl": path})
		self.assertIn(f"fileUrl: {path}\n", text)
		self.assertEqual(media_references(text), {path.lstrip("/")})

	def test_changed_files_rewrites_wrapped_media_paths(self):
		path = "content/publications/dmm.md"
		wrapped = "---\nslug: dmm\nfileUrl: /media/publications/Long Report\n  Name (1).pdf\n---\n"
		planned = to_markdown({"slug": "dmm", "fileUrl": "/media/publications/Long Report Name (1).pdf"})
		self.assertEqual(parse_frontmatter(wrapped), parse_frontmatter(planned))
		self.assertEqual(changed_files({path: wrapped}, [(path, planned)]), [(path, planned)])

	def test_changed_files_skips_identical_content(self):
		planned = [("content/team/a.md", "one"), ("content/team/b.md", "two")]
		self.assertEqual(
			changed_files({"content/team/a.md": "one"}, planned),
			[("content/team/b.md", "two")],
		)

	def test_changed_files_skips_load_backup_noise(self):
		make_website_employee("Anita Onyango", show_on_website=0)
		github = {
			"content/settings/general.md": SETTINGS_MD,
			"content/homepage/home.md": HOME_WITH_TEAM_AND_PARTNERS,
			"content/privacy/privacy.md": PRIVACY_MD,
			"content/publications/january-2025-update.md": PUBLICATION_WITH_YAML_NOISE,
			"content/team/anita-onyango.md": TEAM_MD,
		}
		load_files(github)
		self.assertEqual(changed_files(github, collect_content_files()), [])

	def test_changed_files_lists_real_desk_edits(self):
		load_files({"content/homepage/home.md": HOME_MD})
		hero = frappe.get_single("Hero")
		hero.hero_title = "Edited hero title"
		hero.save(ignore_permissions=True)
		changed = changed_files(
			{"content/homepage/home.md": HOME_MD},
			collect_content_files(),
		)
		self.assertTrue(any(path == "content/homepage/home.md" for path, _content in changed))

	def test_preserve_unmanaged_keeps_homepage_team_and_drops_legacy_partners(self):
		load_files({"content/homepage/home.md": HOME_MD})
		hero = frappe.get_single("Hero")
		hero.hero_title = "Edited hero title"
		hero.save(ignore_permissions=True)
		planned = dict(collect_content_files())["content/homepage/home.md"]
		merged = preserve_unmanaged_frontmatter(HOME_MD, planned)
		data = parse_frontmatter(merged)
		self.assertEqual(data["hero"]["title"], "Edited hero title")
		self.assertEqual(data["team"][0]["name"], "Ignored Homepage Team")
		self.assertNotIn("partners", data)

	def test_preserve_unmanaged_drops_a_cleared_page_url(self):
		existing = to_markdown(
			{
				"slug": "pit-emptying",
				"title": "Pit emptying",
				"publishedAt": "2026-10-15",
				"type": "Case study",
				"summary": "Summary.",
				"topics": ["Pit emptying"],
				"featured": False,
				"fileUrl": "/media/publications/paper.pdf",
				"pageUrl": "/media/publications/paper.pdf",
				"editorNote": "Kept",
			}
		)
		planned = to_markdown(
			{
				"slug": "pit-emptying",
				"title": "Pit emptying",
				"publishedAt": "2026-10-15",
				"type": "Case study",
				"summary": "Summary.",
				"topics": ["Pit emptying"],
				"featured": False,
				"fileUrl": "/media/publications/paper.pdf",
			}
		)
		merged = preserve_unmanaged_frontmatter(
			existing, planned, path="content/publications/pit-emptying.md"
		)
		data = parse_frontmatter(merged)
		self.assertNotIn("pageUrl", data)
		self.assertEqual(data["fileUrl"], "/media/publications/paper.pdf")
		self.assertEqual(data["editorNote"], "Kept")

	def test_collect_includes_team_and_settings_paths(self):
		settings = frappe.get_single("Site Settings")
		settings.update(
			{
				"organization_name": "Opero Services Ltd",
				"email": "info@example.com",
				"communications_email": "comms@example.com",
				"phone": "+254 115 816297",
			}
		)
		settings.save(ignore_permissions=True)
		make_website_employee("Anita Onyango", role="Communications")
		paths = [path for path, _content in collect_content_files()]
		self.assertIn("content/settings/general.md", paths)
		self.assertIn("content/team/anita-onyango.md", paths)

	def test_get_blob_bytes_reads_a_file_the_contents_api_would_not_return(self):
		def transport(method, url, json=None):
			if url.endswith("/commits/main"):
				return {"sha": "base-sha", "commit": {"tree": {"sha": "tree-sha"}}}
			if url.endswith("/git/trees/tree-sha?recursive=1"):
				return {"tree": [{"type": "blob", "path": "media/big.jpg", "sha": "big-sha"}]}
			if url.endswith("/git/blobs/big-sha"):
				return {"content": base64.b64encode(b"large-bytes").decode() + "\n"}
			raise AssertionError(url)

		repo = ContentRepo("token", "opero-con/opero-content", transport=transport)
		self.assertEqual(repo.get_blob_bytes("media/big.jpg", "main"), b"large-bytes")
		self.assertIsNone(repo.get_blob_bytes("media/missing.jpg", "main"))

	def test_existing_files_reports_progress(self):
		seen = []

		def transport(method, url, json=None):
			if url.endswith("/commits/main"):
				return {"sha": "base-sha", "commit": {"tree": {"sha": "tree-sha"}}}
			if url.endswith("/git/trees/tree-sha?recursive=1"):
				return {"tree": []}
			if "content%2Fteam%2Fa.md" in url or url.endswith("content/team/a.md?ref=main"):
				return {"content": base64.b64encode(b"one").decode()}
			if "content%2Fteam%2Fb.md" in url or url.endswith("content/team/b.md?ref=main"):
				raise GithubError("GitHub GET failed (404).")
			raise AssertionError(url)

		repo = ContentRepo("token", "opero-con/opero-content", transport=transport)
		found = repo.existing_files(
			["content/team/a.md", "content/team/b.md"],
			"main",
			on_progress=lambda done, total, path: seen.append((done, total, path)),
		)
		self.assertEqual(found, {"content/team/a.md": "one"})
		self.assertEqual({(done, total) for done, total, _path in seen}, {(1, 2), (2, 2)})
		self.assertEqual({path for _done, _total, path in seen}, {"content/team/a.md", "content/team/b.md"})

	def test_commit_files_updates_main_without_a_pull_request(self):
		calls = []

		def transport(method, url, json=None):
			calls.append((method, url, json))
			if url.endswith("/commits/main"):
				return {"sha": "base-sha", "commit": {"tree": {"sha": "tree-sha"}}}
			if url.endswith("/git/blobs"):
				return {"sha": "blob-sha"}
			if url.endswith("/git/trees"):
				return {"sha": "new-tree"}
			if url.endswith("/git/commits") and method == "POST":
				return {"sha": "commit-sha"}
			if method == "PATCH" and url.endswith("/git/refs/heads/main"):
				return {"object": {"sha": "commit-sha"}}
			raise AssertionError((method, url))

		repo = ContentRepo("token", "opero-con/opero-content", transport=transport)
		result = repo.commit_files(
			[("content/team/anita-onyango.md", "---\nname: Anita\n---\n")],
			message="content: update public site from desk",
		)
		self.assertEqual(result["sha"], "commit-sha")
		self.assertEqual(
			result["html_url"],
			"https://github.com/opero-con/opero-content/commit/commit-sha",
		)
		patch = next(call for call in calls if call[0] == "PATCH")
		self.assertTrue(patch[1].endswith("/git/refs/heads/main"))
		self.assertEqual(patch[2], {"sha": "commit-sha", "force": False})
		self.assertFalse(any("/pulls" in call[1] for call in calls))
		self.assertFalse(any(call[0] == "POST" and call[1].endswith("/git/refs") for call in calls))

	def test_deleted_managed_files_plans_missing_publications_and_team(self):
		planned = [
			"content/settings/general.md",
			"content/homepage/home.md",
			"content/privacy/privacy.md",
			"content/team/anita-onyango.md",
			"content/publications/keep-me.md",
		]
		remote = [
			"content/settings/general.md",
			"content/homepage/home.md",
			"content/privacy/privacy.md",
			"content/team/anita-onyango.md",
			"content/team/gone.md",
			"content/publications/keep-me.md",
			"content/publications/old-update.md",
		]
		self.assertEqual(
			deleted_managed_files(
				planned,
				remote,
				("content/publications/", "content/team/"),
			),
			[
				("content/team/gone.md", None),
				("content/publications/old-update.md", None),
			],
		)
		self.assertEqual(
			deleted_managed_files(
				[],
				[
					"content/settings/general.md",
					"content/homepage/home.md",
					"content/privacy/privacy.md",
					"content/publications/old-update.md",
				],
				("content/publications/", "content/team/"),
			),
			[("content/publications/old-update.md", None)],
		)

	def test_commit_files_sends_null_sha_to_delete(self):
		calls = []

		def transport(method, url, json=None):
			calls.append((method, url, json))
			if url.endswith("/commits/main"):
				return {"sha": "base-sha", "commit": {"tree": {"sha": "tree-sha"}}}
			if url.endswith("/git/blobs"):
				return {"sha": "blob-sha"}
			if url.endswith("/git/trees"):
				return {"sha": "new-tree"}
			if url.endswith("/git/commits") and method == "POST":
				return {"sha": "commit-sha"}
			if method == "PATCH" and url.endswith("/git/refs/heads/main"):
				return {"object": {"sha": "commit-sha"}}
			raise AssertionError((method, url))

		repo = ContentRepo("token", "opero-con/opero-content", transport=transport)
		result = repo.commit_files(
			[
				("content/team/anita-onyango.md", "---\nname: Anita\n---\n"),
				("content/publications/old-update.md", None),
			],
			message="content: update public site from desk",
		)
		self.assertEqual(result["sha"], "commit-sha")
		blob_posts = [call for call in calls if call[0] == "POST" and call[1].endswith("/git/blobs")]
		self.assertEqual(len(blob_posts), 1)
		self.assertEqual(blob_posts[0][2]["content"], "---\nname: Anita\n---\n")
		tree_post = next(call for call in calls if call[0] == "POST" and call[1].endswith("/git/trees"))
		self.assertEqual(
			tree_post[2]["tree"],
			[
				{
					"path": "content/team/anita-onyango.md",
					"mode": "100644",
					"type": "blob",
					"sha": "blob-sha",
				},
				{
					"path": "content/publications/old-update.md",
					"mode": "100644",
					"type": "blob",
					"sha": None,
				},
			],
		)

	def test_new_publication_defaults_to_draft_and_is_kept(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Draft Newsletter",
				"published_on": "2026-08-01",
				"publication_type": "Newsletter",
				"summary": "Still being written in Cubenet.",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(doc.status, "Draft")
		self.assertFalse(doc.show_on_website)
		files, keep = collect_content_plan()
		path = "content/publications/draft-newsletter.md"
		self.assertNotIn(path, dict(files))
		self.assertIn(path, keep)

	def test_published_publication_is_written(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Already Live",
				"published_on": "2026-08-01",
				"publication_type": "Newsletter",
				"summary": "Published stays on-site and is included in the next write.",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(doc.status, "To publish")
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Published")
		self.assertTrue(doc.show_on_website)
		files, keep = collect_content_plan()
		path = "content/publications/already-live.md"
		self.assertIn(path, dict(files))
		self.assertNotIn(path, keep)

	def test_unpublished_publication_is_omitted_for_delete(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Live Then Pulled",
				"published_on": "2026-08-01",
				"publication_type": "Newsletter",
				"summary": "Was live, now unpublished.",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Published")
		doc.show_on_website = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "To unpublish")
		files, keep = collect_content_plan()
		path = "content/publications/live-then-pulled.md"
		self.assertNotIn(path, dict(files))
		self.assertNotIn(path, keep)

	def test_unpublished_employee_is_written_inactive(self):
		doc = make_website_employee("Hidden Editor", role="Editor", sort_order=40)
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Active")
		self.assertEqual(doc.website_status, "Published")
		doc.show_on_website = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "Active")
		self.assertEqual(doc.website_status, "To unpublish")
		files, _keep = collect_content_plan()
		path = "content/team/hidden-editor.md"
		self.assertIn(path, dict(files))
		self.assertFalse(parse_frontmatter(dict(files)[path])["active"])

	def test_publish_settles_to_publish_to_published(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Ready Newsletter",
				"published_on": "2026-08-01",
				"publication_type": "Newsletter",
				"summary": "Queued, then the deploy marks it live.",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(doc.status, "To publish")
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Published")
		self.assertTrue(doc.show_on_website)

	def test_publish_settles_to_unpublish_to_draft(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Take Me Down",
				"published_on": "2026-08-01",
				"publication_type": "Newsletter",
				"summary": "Queued to come off, then the deploy returns it to Draft.",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Published")
		doc.show_on_website = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "To unpublish")
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Draft")
		self.assertFalse(doc.show_on_website)
		files, keep = collect_content_plan()
		path = "content/publications/take-me-down.md"
		self.assertNotIn(path, dict(files))
		self.assertIn(path, keep)

	def test_home_page_is_always_written(self):
		frappe.get_single("Hero").db_set("hero_title", "Always on the public site", update_modified=False)
		home = frappe.get_single("Home Page")
		home.db_set("status", "Draft")
		home.reload()
		home.save(ignore_permissions=True)
		self.assertEqual(home.status, "To update")
		self.assertFalse(home.meta.has_field("show_on_website"))
		home.db_set("status", "Draft")
		files, keep = collect_content_plan()
		self.assertIn("content/homepage/home.md", dict(files))
		self.assertNotIn("content/homepage/home.md", keep)

	def test_always_on_site_singles_have_no_show_on_website(self):
		for doctype in ("Home Page", "Privacy policy", "Site Settings"):
			self.assertFalse(frappe.get_meta(doctype).has_field("show_on_website"), doctype)
		self.assertTrue(frappe.get_meta("Publication").has_field("show_on_website"))
		self.assertTrue(frappe.get_meta("Employee").has_field("show_on_website"))
		self.assertTrue(frappe.get_meta("Stakeholder Website Listing").has_field("show_on_website"))

	def test_always_on_published_save_queues_to_update(self):
		home = frappe.get_single("Home Page")
		home.db_set("status", "Published")
		hero = frappe.get_single("Hero")
		hero.hero_title = "Edited while already live"
		hero.save(ignore_permissions=True)
		home.reload()
		self.assertEqual(home.status, "To update")
		self.assertEqual(
			pending_push_for_doc(home),
			[{"path": "content/homepage/home.md", "action": "update"}],
		)
		settle_publish_statuses()
		home.reload()
		self.assertEqual(home.status, "Published")

	def test_optional_published_save_queues_to_update(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Live Then Edited",
				"published_on": "2026-08-01",
				"publication_type": "Newsletter",
				"summary": "Already live; a Desk edit should re-queue deploy.",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Published")
		doc.summary = "Edited while already live"
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "To update")
		self.assertTrue(doc.show_on_website)

	def test_enterprise_show_on_website_queues_content_path(self):
		doc = frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_types": [{"stakeholder_type": "Enterprise"}],
				"stakeholder_name": "Gasia Poa Test",
				"status": "Active Support",
				"website_listings": [{"section": "Enterprises", "show_on_website": 1, "sort_order": 10}],
			}
		).insert(ignore_permissions=True)
		listing = doc.get_listing("Enterprises")
		self.assertEqual(doc.status, "Active Support")
		self.assertEqual(listing.website_status, "To publish")
		self.assertEqual(
			pending_push_for_doc(doc),
			[{"path": "content/enterprises/gasia-poa-test.md", "action": "update"}],
		)
		self.assertEqual(
			listing.to_site_frontmatter(),
			{
				"name": "Gasia Poa Test",
				"order": 10,
				"active": True,
			},
		)
		self.assertFalse(frappe.get_meta("Stakeholder").has_field("slug"))
		files, _keep = collect_content_plan()
		self.assertIn("content/enterprises/gasia-poa-test.md", dict(files))
		frontmatter = parse_frontmatter(dict(files)["content/enterprises/gasia-poa-test.md"])
		self.assertEqual(frontmatter["name"], "Gasia Poa Test")
		self.assertTrue(frontmatter["active"])
		settle_publish_statuses()
		doc.reload()
		listing = doc.get_listing("Enterprises")
		self.assertEqual(doc.status, "Active Support")
		self.assertEqual(listing.website_status, "Published")
		listing.show_on_website = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "Active Support")
		self.assertEqual(listing.website_status, "To unpublish")
		self.assertEqual(
			pending_push_for_doc(doc),
			[{"path": "content/enterprises/gasia-poa-test.md", "action": "update"}],
		)
		self.assertFalse(listing.to_site_frontmatter()["active"])

	def test_partner_listing_queues_independent_content_path(self):
		doc = frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_types": [{"stakeholder_type": "Partner"}],
				"stakeholder_name": "Practica Foundation",
				"website": "https://www.practica.example",
				"website_listings": [{"section": "Partners", "show_on_website": 1, "sort_order": 20}],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(doc.get_listing("Partners").website_status, "To publish")
		self.assertEqual(
			pending_push_for_doc(doc),
			[{"path": "content/partners/practica-foundation.md", "action": "update"}],
		)
		files, _keep = collect_content_plan()
		frontmatter = parse_frontmatter(dict(files)["content/partners/practica-foundation.md"])
		self.assertEqual(frontmatter["name"], "Practica Foundation")
		self.assertEqual(frontmatter["url"], "https://www.practica.example")
		self.assertTrue(frontmatter["active"])
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.get_listing("Partners").website_status, "Published")

	def test_renaming_a_stakeholder_queues_the_old_file_in_each_live_section(self):
		doc = frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_types": [{"stakeholder_type": "Enterprise"}, {"stakeholder_type": "Partner"}],
				"stakeholder_name": "Old Name Works",
				"website_listings": [
					{"section": "Enterprises", "show_on_website": 1},
					{"section": "Partners", "show_on_website": 0},
				],
			}
		).insert(ignore_permissions=True)
		settle_publish_statuses()
		doc.reload()
		doc.stakeholder_name = "New Name Works"
		doc.save(ignore_permissions=True)
		self.assertEqual(
			sorted((row["path"], row["action"]) for row in pending_push_for_doc(doc)),
			[
				("content/enterprises/new-name-works.md", "update"),
				("content/enterprises/old-name-works.md", "delete"),
			],
		)

	def test_show_on_website_sets_status(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Checkbox Flow",
				"published_on": "2026-08-01",
				"publication_type": "Newsletter",
				"summary": "Checkbox queues publish; the deploy settles the result.",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(doc.status, "Draft")
		doc.show_on_website = 1
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "To publish")
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Published")
		self.assertTrue(doc.show_on_website)
		doc.show_on_website = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "To unpublish")
		settle_publish_statuses()
		doc.reload()
		self.assertEqual(doc.status, "Draft")
		self.assertFalse(doc.show_on_website)

	def test_retick_before_deploy_follows_whether_the_record_is_live(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Changed My Mind",
				"published_on": "2026-08-01",
				"publication_type": "Newsletter",
				"summary": "Ticked and unticked before any deploy.",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		doc.show_on_website = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "Draft")
		doc.show_on_website = 1
		doc.save(ignore_permissions=True)
		settle_publish_statuses()
		doc.reload()
		doc.show_on_website = 0
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "To unpublish")
		doc.show_on_website = 1
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.status, "To update")

	def test_content_label_for_resolves_live_docs_and_falls_back(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Q1 Newsletter",
				"slug": "q1-newsletter",
				"publication_type": "Newsletter",
				"published_on": "2026-01-01",
				"summary": "Summary",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(
			content_label_for(f"content/publications/{doc.slug}.md"),
			{
				"title": "Q1 Newsletter",
				"group": "Publications",
				"doctype": "Publication",
				"docname": doc.name,
				"is_single": False,
			},
		)
		self.assertEqual(
			content_label_for("content/publications/gone-forever.md"),
			{
				"title": "Gone Forever",
				"group": "Publications",
				"doctype": None,
				"docname": None,
				"is_single": False,
			},
		)
		self.assertEqual(
			content_label_for("content/homepage/home.md"),
			{
				"title": "Home Page",
				"group": "Site pages",
				"doctype": "Home Page",
				"docname": None,
				"is_single": True,
			},
		)

	def test_content_label_for_enterprise_matches_by_slug_not_name(self):
		frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_name": "Acme Water Ltd",
				"stakeholder_types": [{"stakeholder_type": "Enterprise"}],
				"website_listings": [{"section": "Enterprises", "show_on_website": 1}],
			}
		).insert(ignore_permissions=True)
		label = content_label_for("content/enterprises/acme-water-ltd.md")
		self.assertEqual(label["title"], "Acme Water Ltd")
		self.assertEqual(label["group"], "Enterprises")
		self.assertEqual(label["doctype"], "Stakeholder")
		self.assertIsNotNone(label["docname"])
		self.assertEqual(
			frappe.db.get_value("Stakeholder Website Listing", label["listing"], "parent"), label["docname"]
		)
		self.assertIsNone(content_label_for("content/partners/acme-water-ltd.md")["docname"])


class _FakeContentRepo:
	base_branch = "main"

	def __init__(self, existing=None, blobs=None, contents=None):
		self._existing = existing or {}
		self._blobs = blobs or {}
		self._contents = contents or {}

	def existing_files(self, paths, ref, on_progress=None):
		return {path: self._existing[path] for path in paths if path in self._existing}

	def tree_blobs(self, ref):
		return dict(self._blobs)

	def get_blob_bytes(self, path, ref):
		return self._contents.get(path)

	def list_markdown(self, prefix, ref):
		return [path for path in self._blobs if path.startswith(prefix) and path.endswith(".md")]


class TestOperoSitePublishMedia(FrappeTestCase):
	def setUp(self):
		frappe.db.delete("Publication")
		clear_website_test_employees()
		frappe.db.delete("Stakeholder")
		frappe.db.delete("Stakeholder Website Listing")
		load_files(
			{
				"content/settings/general.md": SETTINGS_MD,
				"content/homepage/home.md": HOME_MD,
				"content/privacy/privacy.md": PRIVACY_MD,
			}
		)

	def test_git_blob_sha_matches_git_hash_object(self):
		self.assertEqual(git_blob_sha(b"test"), "30d74d258442c7c65512eafab474568dd706c430")

	def test_export_rewrites_desk_hero_image_and_keeps_media_paths(self):
		file_doc = _attach_png("Opero_Logo_HR_Transparent.png", b"fake-png-bytes")
		hero = frappe.get_single("Hero")
		hero.append("hero_images", {"image": file_doc.file_url, "note": "Kenya · East Africa"})
		hero.save(ignore_permissions=True)
		text, media = export_markdown_media(
			"content/homepage/home.md",
			dict(collect_content_files())["content/homepage/home.md"],
		)
		hero = parse_frontmatter(text)["hero"]
		public = f"/media/homepage/{file_doc.file_name}"
		self.assertEqual(hero["image"], "/media/homepage/opero-wash-hub.jpg")
		self.assertEqual(hero["carousel"][-1]["image"], public)
		self.assertEqual(media, [(public.lstrip("/"), b"fake-png-bytes")])

	def test_export_rewrites_publication_pdf(self):
		from frappe.utils.file_manager import save_file

		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "January PDF",
				"published_on": "2025-01-30",
				"publication_type": "Newsletter",
				"summary": "Has an attached PDF.",
			}
		).insert(ignore_permissions=True)
		content = _minimal_pdf()
		file_doc = save_file("january-update.pdf", content, "Publication", doc.name, is_private=1)
		doc.file_url = file_doc.file_url
		doc.save(ignore_permissions=True)
		text, media = export_markdown_media(
			f"content/publications/{doc.slug}.md",
			to_markdown(doc.to_site_frontmatter()),
		)
		public = f"/media/publications/{file_doc.file_name}"
		self.assertEqual(parse_frontmatter(text)["fileUrl"], public)
		self.assertEqual(media, [(public.lstrip("/"), content)])
		self.assertNotIn("/private/files/", text)
		self.assertNotIn("/files/", text)

	def test_planned_changes_commits_new_desk_image(self):
		file_doc = _attach_png("Opero_Logo_HR_Transparent.png", b"fake-png-bytes")
		hero = frappe.get_single("Hero")
		hero.append("hero_images", {"image": file_doc.file_url, "note": "Kenya · East Africa"})
		hero.save(ignore_permissions=True)
		files = dict(
			planned_content_changes(
				_FakeContentRepo(
					existing={
						"content/settings/general.md": SETTINGS_MD,
						"content/homepage/home.md": HOME_MD,
						"content/privacy/privacy.md": PRIVACY_MD,
					}
				)
			)
		)
		repo_path = f"media/homepage/{file_doc.file_name}"
		self.assertEqual(files[repo_path], b"fake-png-bytes")
		self.assertIn(f"/{repo_path}", files["content/homepage/home.md"])
		self.assertNotIn("/private/files/", files["content/homepage/home.md"])
		self.assertNotIn("/files/", files["content/homepage/home.md"])

	def test_content_diff_reports_unified_diff_for_a_changed_publication(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Change Log",
				"slug": "change-log",
				"publication_type": "Newsletter",
				"published_on": "2026-01-01",
				"summary": "New summary",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		path = f"content/publications/{doc.slug}.md"
		planned = dict(collect_content_files())[path]
		existing = planned.replace("New summary", "Old summary")
		repo = _FakeContentRepo(
			existing={
				"content/settings/general.md": SETTINGS_MD,
				"content/homepage/home.md": HOME_MD,
				"content/privacy/privacy.md": PRIVACY_MD,
				path: existing,
			}
		)
		result = content_diff(repo, path)
		self.assertEqual(result["title"], "Change Log")
		self.assertEqual(result["group"], "Publications")
		self.assertEqual(result["doctype"], "Publication")
		self.assertEqual(result["docname"], "change-log")
		self.assertTrue(any(line.startswith("-") and "Old summary" in line for line in result["diff"]))
		self.assertTrue(any(line.startswith("+") and "New summary" in line for line in result["diff"]))

	def test_content_diff_marks_brand_new_publication(self):
		doc = frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Brand New",
				"slug": "brand-new",
				"publication_type": "Newsletter",
				"published_on": "2026-01-01",
				"summary": "Summary",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		path = f"content/publications/{doc.slug}.md"
		repo = _FakeContentRepo(
			existing={
				"content/settings/general.md": SETTINGS_MD,
				"content/homepage/home.md": HOME_MD,
				"content/privacy/privacy.md": PRIVACY_MD,
			}
		)
		result = content_diff(repo, path)
		self.assertTrue(result["is_new"])
		self.assertTrue(any("Brand New" in line for line in result["diff"]))

	def test_content_diff_reports_a_file_with_nothing_pending(self):
		repo = _FakeContentRepo(
			existing={
				"content/settings/general.md": SETTINGS_MD,
				"content/homepage/home.md": HOME_MD,
				"content/privacy/privacy.md": PRIVACY_MD,
			}
		)
		result = content_diff(repo, "content/publications/not-pending.md")
		self.assertEqual(result["diff"], [])
		self.assertIn("Nothing pending", result["message"])

	def test_planned_changes_skips_identical_media_blob(self):
		file_doc = _attach_png("Opero_Logo_HR_Transparent.png", b"fake-png-bytes")
		hero = frappe.get_single("Hero")
		hero.append("hero_images", {"image": file_doc.file_url, "note": "Kenya · East Africa"})
		hero.save(ignore_permissions=True)
		rewritten, media = export_planned_media(collect_content_files())
		repo_path, blob = media[0]
		files = planned_content_changes(
			_FakeContentRepo(existing=dict(rewritten), blobs={repo_path: git_blob_sha(blob)})
		)
		self.assertEqual(files, [])

	def test_planned_changes_prunes_orphaned_enterprise_media(self):
		files = planned_content_changes(
			_FakeContentRepo(blobs={"media/enterprises/old-logo.png": "deadbeef"})
		)
		self.assertIn(("media/enterprises/old-logo.png", None), files)

	def test_planned_changes_keeps_media_referenced_by_current_enterprise(self):
		from frappe.utils.file_manager import save_file

		doc = frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_types": [{"stakeholder_type": "Enterprise"}],
				"stakeholder_name": "Gasia Poa",
				"website_listings": [{"section": "Enterprises", "show_on_website": 1}],
			}
		).insert(ignore_permissions=True)
		file_doc = save_file("gasia-poa.png", b"fake-png-bytes", "Stakeholder", doc.name, is_private=0)
		doc.logo = file_doc.file_url
		doc.save(ignore_permissions=True)
		repo_path = f"media/enterprises/{file_doc.file_name}"
		files = planned_content_changes(_FakeContentRepo(blobs={repo_path: "deadbeef"}))
		self.assertNotIn((repo_path, None), files)

	def test_planned_changes_keeps_media_loaded_as_plain_reference(self):
		"""Reproduces dfb3a26: load_from_website() sets Publication.cover (and
		Employee.portrait) to a plain /media/... string rather than
		re-uploading it as a Desk file — that's the normal state for every
		publication and team member after an ordinary load. A deploy must
		still recognize that reference as wanted, not orphaned."""
		frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Honey Dipper",
				"published_on": "2024-10-18",
				"publication_type": "Case study",
				"summary": "Waterless toilet testing.",
				"cover": "/media/publications/honey-dipper.webp",
				"status": "Published",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		repo_path = "media/publications/honey-dipper.webp"
		files = planned_content_changes(_FakeContentRepo(blobs={repo_path: "deadbeef"}))
		self.assertNotIn((repo_path, None), files)

	def test_planned_changes_refuse_a_reference_to_missing_media(self):
		planned = [
			(
				"content/publications/lost-report.md",
				to_markdown({"slug": "lost-report", "fileUrl": "/media/publications/Lost Report (1).pdf"}),
			)
		]
		with patch("opero.opero_site.publish.collect_content_plan", return_value=(planned, [])):
			with self.assertRaises(frappe.ValidationError) as raised:
				planned_content_changes(_FakeContentRepo())
		self.assertIn("media/publications/Lost Report (1).pdf", str(raised.exception))

	def test_planned_changes_resolve_folded_media_in_kept_files(self):
		draft = "content/publications/draft.md"
		folded = "---\nslug: draft\nfileUrl: /media/publications/Long Report\n  Name (1).pdf\n---\n"
		repo_path = "media/publications/Long Report Name (1).pdf"
		repo = _FakeContentRepo(existing={draft: folded}, blobs={repo_path: "deadbeef", draft: "cafe"})
		with patch("opero.opero_site.publish.collect_content_plan", return_value=([], [draft])):
			files = planned_content_changes(repo)
		self.assertNotIn((repo_path, None), files)

	def test_planned_changes_frame_a_cover_that_lives_only_in_the_content_repo(self):
		canvas = Image.new("L", (400, 160), 255)
		draw = ImageDraw.Draw(canvas)
		for x in range(0, 400, 8):
			draw.line([(x, 0), (x, 160)], fill=0, width=2)
		buffer = io.BytesIO()
		canvas.save(buffer, format="PNG")
		frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Wide Slide",
				"published_on": "2026-09-09",
				"publication_type": "Overview",
				"summary": "A slide cover loaded from the website.",
				"cover": "/media/publications/slide.png",
				"status": "Published",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		repo_path = "media/publications/slide.png"
		repo = _FakeContentRepo(blobs={repo_path: "deadbeef"}, contents={repo_path: buffer.getvalue()})

		files = dict(planned_content_changes(repo))

		self.assertEqual(frappe.db.get_value("Publication", {"slug": "wide-slide"}, "cover_fit"), "contain")
		self.assertIn("coverFit: contain", files["content/publications/wide-slide.md"])

	def test_planned_changes_keep_framing_already_set_on_github(self):
		frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Tuned Cover",
				"published_on": "2026-09-09",
				"publication_type": "Overview",
				"summary": "Crop tuned by hand on GitHub.",
				"cover": "/media/publications/tuned.png",
				"status": "Published",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)
		tuned = (
			"---\nslug: tuned-cover\ncover: /media/publications/tuned.png\ncoverPosition: center 40%\n---\n"
		)
		repo = _FakeContentRepo(existing={"content/publications/tuned-cover.md": tuned})

		planned_content_changes(repo)

		self.assertEqual(
			frappe.db.get_value("Publication", {"slug": "tuned-cover"}, "cover_position"), "center 40%"
		)

	def test_planned_changes_leave_framing_alone_when_the_cover_is_not_in_the_repo(self):
		frappe.get_doc(
			{
				"doctype": "Publication",
				"title": "Missing Cover",
				"published_on": "2026-09-09",
				"publication_type": "Overview",
				"summary": "Cover file is not in the repository.",
				"cover": "/media/publications/gone.png",
				"status": "Published",
				"show_on_website": 1,
			}
		).insert(ignore_permissions=True)

		planned_content_changes(_FakeContentRepo())

		self.assertFalse(frappe.db.get_value("Publication", {"slug": "missing-cover"}, "cover_position"))

	def test_planned_changes_still_prunes_media_for_deleted_publication(self):
		"""The fix must not defeat the original point of a865eb9: media for a
		publication that no longer exists at all should still be pruned."""
		files = planned_content_changes(
			_FakeContentRepo(blobs={"media/publications/deleted-report.pdf": "deadbeef"})
		)
		self.assertIn(("media/publications/deleted-report.pdf", None), files)

	def test_commit_files_sends_base64_for_binary(self):
		calls = []

		def transport(method, url, json=None):
			calls.append((method, url, json))
			if url.endswith("/commits/main"):
				return {"sha": "base-sha", "commit": {"tree": {"sha": "tree-sha"}}}
			if url.endswith("/git/blobs"):
				return {"sha": "blob-sha"}
			if url.endswith("/git/trees"):
				return {"sha": "new-tree"}
			if url.endswith("/git/commits") and method == "POST":
				return {"sha": "commit-sha"}
			if method == "PATCH" and url.endswith("/git/refs/heads/main"):
				return {"object": {"sha": "commit-sha"}}
			raise AssertionError((method, url))

		repo = ContentRepo("token", "opero-con/opero-content", transport=transport)
		repo.commit_files(
			[("media/homepage/logo.png", b"fake-png-bytes")],
			message="content: update public site from desk",
		)
		blob_post = next(call for call in calls if call[0] == "POST" and call[1].endswith("/git/blobs"))
		self.assertEqual(blob_post[2]["encoding"], "base64")
		self.assertEqual(blob_post[2]["content"], base64.b64encode(b"fake-png-bytes").decode("ascii"))


def _attach_png(file_name: str, content: bytes):
	from frappe.utils.file_manager import save_file

	return save_file(file_name, content, "Hero", "Hero", is_private=1)


def _minimal_pdf() -> bytes:
	from io import BytesIO

	from pypdf import PdfWriter

	buffer = BytesIO()
	writer = PdfWriter()
	writer.add_blank_page(width=72, height=72)
	writer.write(buffer)
	return buffer.getvalue()
