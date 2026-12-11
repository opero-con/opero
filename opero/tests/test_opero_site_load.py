"""Load opero-content Markdown into Opero Site DocTypes."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from opero.opero_site.github import ContentRepo, GithubError
from opero.opero_site.load import load_files, matches_website, slug_from_path
from opero.opero_site.markdown import (
	canonical_frontmatter,
	parse_frontmatter,
	same_managed_content,
	to_markdown,
)
from opero.tests.website_employee import clear_website_test_employees, make_website_employee

SETTINGS_MD = """---
organizationName: Opero Services Ltd
email: info@example.com
communicationsEmail: comms@example.com
phone: "+254 115 816297"
trainingPhone: "+254 726 244882"
offices:
  - label: Nairobi Office
    building: Wood Avenue Plaza, 9th floor
    street: Off Argwings Kodhek Road
    city: Nairobi
    country: Kenya
linkedinUrl: https://www.linkedin.com/company/opero-services
twitterUrl: https://twitter.com/OPERO_KE
seo:
  title: Opero | Scaling WASH Enterprise and Innovation
  description: Opero scales WASH enterprises across East Africa.
  canonicalUrl: https://opero-services.com
---
"""

HOME_MD = """---
hero:
  eyebrow: Scaling WASH
  title: From idea to lasting WASH impact.
  description: Practical support for WASH enterprises.
  image: /media/homepage/opero-wash-hub.jpg
  imageAlt: Aerial view of WASH work
  note: Kenya · East Africa
  imageFocus: top
  carousel:
    - image: /media/homepage/pupu-pump-team.jpg
      note: Kisumu · Kenya
      imageFocus: left
    - /media/homepage/fecal-sludge-treatment-tower.jpg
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
team:
  - name: Ignored Homepage Team
    role: Should not be imported
---
"""

PRIVACY_MD = """---
lastReviewed: 2026-07-23
sections:
  - heading: Who is responsible
    paragraphs:
      - Opero Services Ltd is the data controller.
    links:
      - label: Privacy mail
        href: https://opero-services.com/privacy
  - heading: Why we use this data
    bullets:
      - Deliver the website
      - Respond to enquiries
---
"""

PUBLICATION_MD = """---
slug: january-2025-update
title: January 2025 Update
publishedAt: 2025-01-30
type: Newsletter
topics:
  - Company update
summary: A recap of Opero's late-2024 work.
featured: true
fileUrl: /downloads/january-2025-update.pdf
body:
  - heading: What we learned
    paragraphs:
      - First paragraph.
      - Second paragraph.
---
"""

COVER_FRAMING_MD = PUBLICATION_MD.replace(
	"featured: true\n",
	"featured: true\ncover: /media/publications/slide.png\ncoverPosition: 48% center\ncoverFit: contain\n",
)

PORTFOLIO_MD = """---
slug: opero-project-portfolio
title: Opero Project Portfolio
publishedAt: 2023-01-01
type: Portfolio
topics:
  - Enterprise support
summary: A 22-page overview of Opero's programmes.
featured: true
fileUrl: /downloads/opero-project-portfolio.pdf
---
"""

OVERVIEW_PAGE_MD = """---
slug: pupu-pump
title: PuPu Pump
publishedAt: 2026-07-10
type: Product
serviceArea: WASH innovation
topics:
  - PuPu Pump
  - Pit emptying
summary: A portable push-pull sanitation pump for pit-latrine emptying.
pageUrl: /pupu-pump.html
---
"""

TEAM_MD = """---
name: Anita Onyango
role: Communications
image: /media/team/anita.jpg
imageAlt: Portrait of Anita Onyango
order: 10
active: true
linkedin: https://www.linkedin.com/in/anita-onyango
---
"""


class TestOperoSiteLoad(FrappeTestCase):
	def test_ordered_body_formatting_changes_are_not_ignored(self):
		path = "content/publications/formatting.md"
		old = {"body": [{"type": "paragraph", "spans": [{"text": "Authors", "bold": True}]}]}
		new = {"body": [{"type": "paragraph", "spans": [{"text": "Authors"}]}]}
		self.assertNotEqual(canonical_frontmatter(path, old), canonical_frontmatter(path, new))
		old["body"][0]["spans"][0]["href"] = "https://before.example"
		new["body"][0]["spans"][0].update(bold=True, href="https://after.example")
		self.assertNotEqual(canonical_frontmatter(path, old), canonical_frontmatter(path, new))

	def test_ordered_body_text_and_list_changes_are_not_ignored(self):
		path = "content/publications/formatting.md"
		for before, after in [
			({"type": "paragraph", "text": "Before"}, {"type": "paragraph", "text": "After"}),
			(
				{"type": "list", "style": "bullet", "items": ["Before"]},
				{"type": "list", "style": "bullet", "items": ["After"]},
			),
		]:
			self.assertNotEqual(
				canonical_frontmatter(path, {"body": [before]}),
				canonical_frontmatter(path, {"body": [after]}),
			)

	def test_import_adopts_portrait_without_overwriting_profile_image(self):
		import base64

		for existing_image in ("", "/files/existing-profile.jpg"):
			with self.subTest(existing_image=existing_image):
				clear_website_test_employees()
				doc = make_website_employee("Anita Onyango", image=existing_image, show_on_website=0)
				repo = MagicMock(base_branch="main")
				repo.get_bytes.return_value = base64.b64decode(
					"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jB1kAAAAASUVORK5CYII="
				)
				files = {"content/team/anita-onyango.md": TEAM_MD}
				load_files(files, repo=repo)
				doc.reload()
				self.assertTrue(doc.portrait.startswith("/files/"))
				self.assertEqual(doc.image, existing_image or doc.portrait)
				self.assertEqual(bool(doc.use_alternative_image), bool(existing_image))
				repo.get_bytes.reset_mock()
				self.assertEqual(sum(load_files(files, repo=repo).values()), 0)
				repo.get_bytes.assert_not_called()

	def test_reimport_adopts_previously_imported_portrait(self):
		import base64

		doc = make_website_employee("Anita Onyango", show_on_website=0)
		repo = MagicMock(base_branch="main")
		repo.get_bytes.return_value = base64.b64decode(
			"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jB1kAAAAASUVORK5CYII="
		)
		files = {"content/team/anita-onyango.md": TEAM_MD}
		load_files(files, repo=repo)
		doc.reload()
		doc.db_set("image", "")
		doc.db_set("use_alternative_image", 1)
		repo.get_bytes.reset_mock()
		self.assertEqual(load_files(files, repo=repo)["team"], 1)
		doc.reload()
		self.assertEqual(doc.image, doc.portrait)
		self.assertFalse(doc.use_alternative_image)
		repo.get_bytes.assert_not_called()

	def test_reimport_repairs_stale_portrait_attachments(self):
		import base64

		from opero.opero_site.load import local_portrait_attachment

		for stale_url in ("/team/anita.jpg", "/files/missing-portrait.jpg"):
			with self.subTest(stale_url=stale_url):
				clear_website_test_employees()
				doc = make_website_employee("Anita Onyango", show_on_website=0)
				repo = MagicMock(base_branch="main")
				repo.get_bytes.return_value = base64.b64decode(
					"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jB1kAAAAASUVORK5CYII="
				)
				files = {"content/team/anita-onyango.md": TEAM_MD}
				load_files(files, repo=repo)
				attachment = frappe.get_doc(
					"File",
					{
						"attached_to_doctype": "Employee",
						"attached_to_name": doc.name,
						"file_name": "anita.jpg",
					},
				)
				attachment.db_set("file_url", stale_url)
				doc.reload()
				doc.db_set("portrait", stale_url)
				repo.get_bytes.reset_mock()
				self.assertEqual(load_files(files, repo=repo)["team"], 1)
				repo.get_bytes.assert_called_once_with("media/team/anita.jpg", "main")
				doc.reload()
				self.assertTrue(doc.portrait.startswith("/files/"))
				self.assertNotEqual(doc.portrait, stale_url)
				self.assertEqual(local_portrait_attachment(doc, "anita.jpg"), doc.portrait)
				repo.get_bytes.reset_mock()
				self.assertEqual(sum(load_files(files, repo=repo).values()), 0)
				repo.get_bytes.assert_not_called()

	def test_legacy_portrait_falls_back_to_public_website(self):
		import base64

		doc = make_website_employee("Ravi Moss", show_on_website=0)
		text = TEAM_MD.replace("Anita Onyango", "Ravi Moss").replace(
			"/media/team/anita.jpg", "/team/ravi-moss.jpg"
		)
		path = "content/team/ravi-moss.md"
		load_files({path: text})
		repo = MagicMock(token="test-token", base_branch="main")
		site_repo = MagicMock()
		site_repo.get_bytes.return_value = None
		response = MagicMock(status_code=200, headers={"Content-Type": "image/jpeg"})
		response.content = base64.b64decode(
			"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jB1kAAAAASUVORK5CYII="
		)
		with (
			patch("opero.opero_site.load.ContentRepo", return_value=site_repo),
			patch("opero.opero_site.load.requests.get", return_value=response) as fetch,
		):
			self.assertEqual(load_files({path: text}, repo=repo)["team"], 1)
			fetch.assert_called_once_with(
				"https://opero-services.com/team/ravi-moss.jpg", timeout=30, allow_redirects=False
			)
			doc.reload()
			self.assertTrue(doc.portrait.startswith("/files/"))
			self.assertEqual(sum(load_files({path: text}, repo=repo).values()), 0)
			self.assertEqual(fetch.call_count, 1)

	def test_legacy_team_portrait_imports_from_site_repository(self):
		import base64

		doc = make_website_employee("Wycliffe Odongo", show_on_website=0)
		path = "content/team/wycliffe-odongo.md"
		text = TEAM_MD.replace("Anita Onyango", "Wycliffe Odongo").replace(
			"/media/team/anita.jpg", "/team/wycliffe-odongo.jpg"
		)
		load_files({path: text})
		repo = MagicMock(token="test-token", base_branch="main")
		site_repo = MagicMock(base_branch="main")
		site_repo.get_bytes.return_value = base64.b64decode(
			"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jB1kAAAAASUVORK5CYII="
		)
		with patch("opero.opero_site.load.ContentRepo", return_value=site_repo) as factory:
			self.assertEqual(load_files({path: text}, repo=repo)["team"], 1)
			factory.assert_called_once_with("test-token", "opero-con/opero-frontend", "main")
		site_repo.get_bytes.assert_called_once_with("public/team/wycliffe-odongo.jpg", "main")
		doc.reload()
		self.assertTrue(doc.portrait.startswith("/files/"))
		with patch("frappe.model.document.Document.save", side_effect=AssertionError("unexpected save")):
			self.assertEqual(sum(load_files({path: text}, repo=repo).values()), 0)

	def test_import_repairs_repository_portrait_and_skips_repeat(self):
		import base64

		doc = make_website_employee("Anita Onyango", show_on_website=0)
		path = "content/team/anita-onyango.md"
		load_files({path: TEAM_MD})
		repo = MagicMock()
		repo.base_branch = "main"
		repo.get_bytes.return_value = base64.b64decode(
			"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jB1kAAAAASUVORK5CYII="
		)
		self.assertEqual(load_files({path: TEAM_MD}, repo=repo)["team"], 1)
		doc.reload()
		self.assertTrue(doc.portrait.startswith("/files/"))
		self.assertFalse(doc.use_alternative_image)
		self.assertEqual(doc.image, doc.portrait)
		repo.get_bytes.assert_called_once_with("media/team/anita.jpg", "main")
		with patch("frappe.model.document.Document.save", side_effect=AssertionError("unexpected save")):
			self.assertEqual(sum(load_files({path: TEAM_MD}, repo=repo).values()), 0)

	def test_reloading_identical_content_skips_all_saves(self):
		make_website_employee("Anita Onyango", show_on_website=0)
		files = {
			"content/settings/general.md": SETTINGS_MD,
			"content/homepage/home.md": HOME_MD,
			"content/privacy/privacy.md": PRIVACY_MD,
			"content/publications/january-2025-update.md": PUBLICATION_MD,
			"content/team/anita-onyango.md": TEAM_MD,
		}
		load_files(files)
		publication = frappe.get_doc("Publication", {"slug": "january-2025-update"})
		self.assertEqual(
			canonical_frontmatter(
				"content/publications/january-2025-update.md", parse_frontmatter(PUBLICATION_MD)
			),
			canonical_frontmatter(
				"content/publications/january-2025-update.md", publication.to_site_frontmatter()
			),
		)
		with patch("frappe.model.document.Document.save", side_effect=AssertionError("unexpected save")):
			self.assertEqual(sum(load_files(files).values()), 0)

	def test_cover_framing_round_trips_through_load_and_deploy_comparison(self):
		path = "content/publications/january-2025-update.md"
		load_files({path: COVER_FRAMING_MD})
		publication = frappe.get_doc("Publication", {"slug": "january-2025-update"})
		self.assertEqual((publication.cover_position, publication.cover_fit), ("48% center", "contain"))
		planned = to_markdown(publication.to_site_frontmatter())
		self.assertTrue(same_managed_content(path, COVER_FRAMING_MD, planned))
		with patch("frappe.model.document.Document.save", side_effect=AssertionError("unexpected save")):
			self.assertEqual(sum(load_files({path: COVER_FRAMING_MD}).values()), 0)

	def test_deploy_comparison_sees_a_change_in_cover_framing(self):
		path = "content/publications/january-2025-update.md"
		self.assertFalse(same_managed_content(path, PUBLICATION_MD, COVER_FRAMING_MD))
		refit = COVER_FRAMING_MD.replace("coverFit: contain\n", "")
		self.assertFalse(same_managed_content(path, COVER_FRAMING_MD, refit))

	def test_load_only_updates_changed_employee_profile(self):
		doc = make_website_employee("Anita Onyango", show_on_website=0)
		path = "content/team/anita-onyango.md"
		load_files({path: TEAM_MD})
		self.assertEqual(load_files({path: TEAM_MD.replace("Communications", "Director")})["team"], 1)
		doc.reload()
		self.assertEqual(doc.role, "Director")

	def setUp(self):
		frappe.db.delete("Topic", {"parenttype": "Publication"})
		frappe.db.delete("Publication")
		clear_website_test_employees()
		frappe.db.delete("Stakeholder")
		frappe.db.delete("Stakeholder Website Listing")

	def test_parse_frontmatter_and_slug_from_path(self):
		self.assertEqual(parse_frontmatter(TEAM_MD)["name"], "Anita Onyango")
		self.assertEqual(slug_from_path("content/team/anita-onyango.md"), "anita-onyango")
		with self.assertRaises(ValueError):
			parse_frontmatter("no frontmatter here")

	def test_load_creates_a_partner_stakeholder(self):
		counts = load_files(
			{
				"content/partners/practica-foundation.md": """---
name: Practica Foundation
url: https://www.practica.example
order: 20
active: true
---
"""
			}
		)
		self.assertEqual(counts["partners"], 1)
		doc = frappe.get_last_doc("Stakeholder", filters={"stakeholder_name": "Practica Foundation"})
		self.assertEqual([row.stakeholder_type for row in doc.stakeholder_types], ["Partner"])
		self.assertEqual(doc.website, "https://www.practica.example")
		listing = doc.get_listing("Partners")
		self.assertEqual(
			(listing.website_status, listing.show_on_website, listing.sort_order), ("Published", 1, 20)
		)

	def test_load_adds_the_partner_listing_to_an_existing_enterprise(self):
		enterprise = frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_types": [{"stakeholder_type": "Enterprise"}],
				"stakeholder_name": "Acme Water",
				"website_listings": [{"section": "Enterprises", "show_on_website": 1}],
			}
		).insert(ignore_permissions=True)
		text = """---
name: Acme Water
order: 3
active: false
---
"""
		self.assertEqual(load_files({"content/partners/acme-water.md": text})["partners"], 1)
		enterprise.reload()
		self.assertEqual([row.section for row in enterprise.website_listings], ["Enterprises", "Partners"])
		self.assertEqual(enterprise.get_listing("Enterprises").website_status, "To publish")
		self.assertEqual(enterprise.get_listing("Partners").website_status, "Draft")
		self.assertEqual(load_files({"content/partners/acme-water.md": text})["partners"], 0)

	def test_load_maps_content_files_and_ignores_home_team(self):
		member = make_website_employee("Anita Onyango", show_on_website=0)
		counts = load_files(
			{
				"content/settings/general.md": SETTINGS_MD,
				"content/homepage/home.md": HOME_MD,
				"content/privacy/privacy.md": PRIVACY_MD,
				"content/publications/january-2025-update.md": PUBLICATION_MD,
				"content/team/anita-onyango.md": TEAM_MD,
				"docs/editor-guide.md": "---\ntitle: ignored\n---\n",
			}
		)
		self.assertEqual(
			counts,
			{
				"settings": 1,
				"home": 1,
				"privacy": 1,
				"publications": 1,
				"team": 1,
				"enterprises": 0,
				"partners": 0,
			},
		)

		settings = frappe.get_single("Site Settings")
		self.assertEqual(settings.organization_name, "Opero Services Ltd")
		self.assertEqual(settings.offices[0].office_label, "Nairobi Office")
		self.assertEqual(settings.seo_title, "Opero | Scaling WASH Enterprise and Innovation")

		hero = frappe.get_single("Hero")
		self.assertEqual(hero.hero_title, "From idea to lasting WASH impact.")
		self.assertEqual(
			[(row.image, row.note, row.image_alt, row.image_focus) for row in hero.hero_images],
			[
				(
					"/media/homepage/opero-wash-hub.jpg",
					"Kenya · East Africa",
					"Aerial view of WASH work",
					"Top",
				),
				("/media/homepage/pupu-pump-team.jpg", "Kisumu · Kenya", "", "Left"),
				("/media/homepage/fecal-sludge-treatment-tower.jpg", "", "", "Center"),
			],
		)
		home = frappe.get_single("Home Page")
		self.assertEqual(home.to_site_frontmatter()["hero"]["image"], "/media/homepage/opero-wash-hub.jpg")
		self.assertEqual(home.to_site_frontmatter()["hero"]["imageFocus"], "top")
		self.assertEqual(
			home.to_site_frontmatter()["hero"]["carousel"],
			[
				{
					"image": "/media/homepage/pupu-pump-team.jpg",
					"note": "Kisumu · Kenya",
					"imageFocus": "left",
				},
				{"image": "/media/homepage/fecal-sludge-treatment-tower.jpg"},
			],
		)
		self.assertEqual(frappe.get_single("About").about_body, "<p>Opero is a Kenyan WASH firm.</p>")
		self.assertEqual(frappe.get_single("Impact").impacts[0].metric_label, "WASH technologies designed")
		self.assertEqual(
			frappe.get_single("Our Work").homepage_summary,
			"To solve WASH challenges.",
		)
		self.assertEqual(
			frappe.get_single("Our Work").page_introduction,
			"To solve WASH challenges, we bring together core expertise in:",
		)
		self.assertEqual(
			frappe.get_single("Our Work").page_conclusion,
			"Our work is grounded in real operating conditions.",
		)
		self.assertEqual(frappe.db.count("Employee", {"name": member.name}), 1)

		privacy = frappe.get_single("Privacy policy")
		self.assertEqual(str(privacy.last_reviewed), "2026-07-23")
		self.assertIn("Privacy mail", privacy.body)
		self.assertIn("https://opero-services.com/privacy", privacy.body)
		self.assertIn("Deliver the website", privacy.body)

		publication = frappe.get_doc("Publication", {"slug": "january-2025-update"})
		self.assertEqual(str(publication.published_on), "2025-01-30")
		self.assertEqual(publication.year, 2025)
		self.assertEqual(publication.publication_type, "Newsletter")
		self.assertEqual([row.topic for row in publication.topics], ["Company update"])
		self.assertTrue(frappe.db.exists("Publication Topic", "Company update"))
		self.assertEqual(publication.file_url, "/downloads/january-2025-update.pdf")
		self.assertEqual(
			publication.body,
			"<h2>What we learned</h2><p>First paragraph.</p><p>Second paragraph.</p>",
		)
		self.assertEqual(
			publication.to_site_frontmatter()["body"],
			[
				{
					"heading": "What we learned",
					"paragraphs": ["First paragraph.", "Second paragraph."],
				}
			],
		)

		member.reload()
		self.assertEqual(member.employee_name, "Anita Onyango")
		self.assertEqual(member.portrait, "/media/team/anita.jpg")
		self.assertEqual(member.sort_order, 10)
		self.assertEqual(member.status, "Active")
		self.assertEqual(member.website_status, "Published")
		self.assertTrue(member.show_on_website)
		self.assertEqual(publication.status, "Published")
		self.assertTrue(publication.show_on_website)

	def test_load_maps_portfolio_type_to_overview(self):
		load_files({"content/publications/opero-project-portfolio.md": PORTFOLIO_MD})
		doc = frappe.get_doc("Publication", {"slug": "opero-project-portfolio"})
		self.assertEqual(doc.publication_type, "Overview")
		self.assertEqual(doc.to_site_frontmatter()["type"], "Overview")

	def test_load_maps_product_page_url(self):
		load_files({"content/publications/pupu-pump.md": OVERVIEW_PAGE_MD})
		doc = frappe.get_doc("Publication", {"slug": "pupu-pump"})
		self.assertEqual(doc.publication_type, "Product")
		self.assertEqual(doc.page_url, "/pupu-pump.html")
		self.assertFalse(doc.published_on)
		self.assertNotIn("publishedAt", doc.to_site_frontmatter())
		self.assertEqual(doc.to_site_frontmatter()["pageUrl"], "/pupu-pump.html")

	def test_load_keeps_extra_local_employees(self):
		local = make_website_employee("Local Only", role="Editor", show_on_website=0)
		remote = make_website_employee("Anita Onyango", show_on_website=0)
		load_files({"content/team/anita-onyango.md": TEAM_MD})
		self.assertTrue(frappe.db.exists("Employee", local.name))
		self.assertTrue(frappe.db.exists("Employee", remote.name))

	def test_load_roundtrip_matches_settings_frontmatter(self):
		load_files({"content/settings/general.md": SETTINGS_MD})
		self.assertEqual(
			frappe.get_single("Site Settings").to_site_frontmatter(),
			parse_frontmatter(SETTINGS_MD),
		)

	def test_list_markdown_uses_recursive_tree(self):
		calls = []

		def transport(method, url, json=None):
			calls.append((method, url, json))
			if url.endswith("/commits/main"):
				return {"sha": "base-sha", "commit": {"tree": {"sha": "tree-sha"}}}
			if "git/trees/tree-sha" in url:
				return {
					"truncated": False,
					"tree": [
						{"path": "content/team/anita-onyango.md", "type": "blob"},
						{"path": "content/settings/general.md", "type": "blob"},
						{"path": "docs/editor-guide.md", "type": "blob"},
						{"path": "content/team", "type": "tree"},
					],
				}
			raise AssertionError(url)

		repo = ContentRepo("token", "opero-con/opero-content", transport=transport)
		self.assertEqual(
			repo.list_markdown("content/", "main"),
			["content/team/anita-onyango.md", "content/settings/general.md"],
		)

	def test_list_markdown_fails_when_truncated(self):
		def transport(method, url, json=None):
			if url.endswith("/commits/main"):
				return {"sha": "base-sha", "commit": {"tree": {"sha": "tree-sha"}}}
			return {"truncated": True, "tree": []}

		repo = ContentRepo("token", "opero-con/opero-content", transport=transport)
		with self.assertRaises(GithubError):
			repo.list_markdown("content/", "main")

	def test_markdown_roundtrip_parse(self):
		text = to_markdown({"name": "Anita Onyango", "active": True, "order": 10})
		self.assertEqual(parse_frontmatter(text), {"name": "Anita Onyango", "active": True, "order": 10})

	def test_load_draft_publication_stays_draft(self):
		load_files(
			{
				"content/publications/still-writing.md": """---
title: Still Writing
publishedAt: 2026-08-01
type: Newsletter
summary: Not ready for the public site.
draft: true
---
"""
			}
		)
		doc = frappe.get_doc("Publication", {"slug": "still-writing"})
		self.assertEqual(doc.status, "Draft")
		self.assertFalse(doc.show_on_website)

	def test_load_inactive_employee_is_unpublished(self):
		doc = make_website_employee("Hidden Person", show_on_website=0)
		load_files(
			{
				"content/team/hidden-person.md": """---
name: Hidden Person
role: Editor
order: 99
active: false
---
"""
			}
		)
		doc.reload()
		self.assertEqual(doc.status, "Active")
		self.assertEqual(doc.website_status, "Draft")
		self.assertFalse(doc.show_on_website)

	def test_load_enterprise_matches_existing_by_name_and_attaches_logo(self):
		existing = frappe.get_doc(
			{
				"doctype": "Stakeholder",
				"stakeholder_types": [{"stakeholder_type": "Enterprise"}],
				"stakeholder_name": "Gasia Poa",
				"status": "Onboarded",
			}
		).insert(ignore_permissions=True)

		# Minimal valid 1x1 PNG so File.insert can strip EXIF.
		png = (
			b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
			b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
			b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
		)

		class _Repo:
			base_branch = "main"

			def get_bytes(self, path, ref):
				if path != "media/enterprises/gasia-poa.png":
					raise AssertionError(path)
				return png

		counts = load_files(
			{
				"content/enterprises/gasia-poa.md": """---
name: Gasia Poa
order: 10
active: true
logo: /media/enterprises/gasia-poa.png
---
"""
			},
			repo=_Repo(),
		)
		self.assertEqual(counts["enterprises"], 1)
		existing.reload()
		self.assertEqual(existing.status, "Onboarded")
		listing = existing.get_listing("Enterprises")
		self.assertEqual(listing.website_status, "Published")
		self.assertTrue(listing.show_on_website)
		self.assertEqual(listing.sort_order, 10)
		self.assertTrue(existing.logo.startswith("/files/") or existing.logo.startswith("/private/files/"))
		self.assertEqual(frappe.db.count("Stakeholder", {"stakeholder_name": "Gasia Poa"}), 1)
		files = {
			"content/enterprises/gasia-poa.md": """---
name: Gasia Poa
order: 10
active: true
logo: /media/enterprises/gasia-poa.png
---
"""
		}
		modified = existing.modified
		attachment_count = frappe.db.count(
			"File", {"attached_to_doctype": "Stakeholder", "attached_to_name": existing.name}
		)
		for _ in range(2):
			self.assertEqual(load_files(files, repo=_Repo())["enterprises"], 0)
			existing.reload()
			self.assertEqual(existing.modified, modified)
			self.assertEqual(
				frappe.db.count(
					"File", {"attached_to_doctype": "Stakeholder", "attached_to_name": existing.name}
				),
				attachment_count,
			)
		# A real content edit must still import.
		files["content/enterprises/gasia-poa.md"] = files["content/enterprises/gasia-poa.md"].replace(
			"order: 10", "order: 11"
		)
		self.assertEqual(load_files(files, repo=_Repo())["enterprises"], 1)
		existing.reload()
		listing = existing.get_listing("Enterprises")
		self.assertEqual(listing.sort_order, 11)
		text = files["content/enterprises/gasia-poa.md"]
		with patch("frappe.core.doctype.file.file.File.exists_on_disk", return_value=False):
			self.assertFalse(matches_website(listing, "content/enterprises/gasia-poa.md", text))
		existing.logo = "/files/different-logo.png"
		self.assertFalse(matches_website(listing, "content/enterprises/gasia-poa.md", text))
