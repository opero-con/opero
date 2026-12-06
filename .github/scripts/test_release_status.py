"""Tests for release_status.py; run with `python -m unittest discover -s .github/scripts`."""

import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("release_status", Path(__file__).with_name("release_status.py"))
release_status = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_status)

CHANGELOG = """# Changelog

## Unreleased

### Fixed

- Something

## 0.3.9 — 2026-12-05

### Added

- Budgets

## 0.3.8 — 2026-12-05

- Older
"""


class TestReleaseStatus(unittest.TestCase):
	def test_code_lines_sum_added_and_removed_and_skip_binaries(self):
		numstat = "10\t5\topero/a.py\n-\t-\topero/logo.png\n0\t3\topero/b.js"
		self.assertEqual(release_status.count_code_lines(numstat), 18)

	def test_new_patches_count_added_entries_only(self):
		diff = "\n".join(
			[
				"+++ b/opero/patches.txt",
				"@@ -1,0 +2,3 @@",
				"+opero.patches.v0_4.first",
				"+[post_model_sync]",
				"+",
				"-opero.patches.v0_4.removed",
				"+opero.patches.v0_4.second",
			]
		)
		self.assertEqual(
			release_status.new_patches(diff), ["opero.patches.v0_4.first", "opero.patches.v0_4.second"]
		)

	def test_release_is_due_at_the_threshold_or_with_any_patch(self):
		self.assertFalse(release_status.is_release_due(199, []))
		self.assertTrue(release_status.is_release_due(200, []))
		self.assertTrue(release_status.is_release_due(800, []))
		self.assertTrue(release_status.is_release_due(0, ["opero.patches.v0_4.first"]))

	def test_summary_verdicts(self):
		due = release_status.summary("v0.3.9", "0.3.9", 800, [], 4)
		self.assertIn("Release due", due)
		self.assertIn("One bump is one release", due)
		self.assertIn("No release needed yet", release_status.summary("v0.3.9", "0.3.9", 20, [], 1))
		self.assertIn("Releases v0.3.10", release_status.summary("v0.3.9", "0.3.10", 800, ["p"], 5))

	def test_changelog_needs_unreleased_notes_until_the_bump(self):
		released = CHANGELOG.replace("## Unreleased\n\n### Fixed\n\n- Something\n\n", "")
		self.assertEqual(release_status.changelog_issue(CHANGELOG, "0.3.9", False, 20), "")
		self.assertIn("## Unreleased", release_status.changelog_issue(released, "0.3.9", False, 20))
		self.assertEqual(release_status.changelog_issue(released, "0.3.9", False, 0), "")

	def test_bump_must_rename_unreleased_to_the_version(self):
		self.assertIn("## 0.3.10", release_status.changelog_issue(CHANGELOG, "0.3.10", True, 20))
		bumped = CHANGELOG.replace("## Unreleased", "## 0.3.10 — 2026-12-06")
		self.assertEqual(release_status.changelog_issue(bumped, "0.3.10", True, 20), "")

	def test_release_notes_are_the_version_section(self):
		self.assertEqual(release_status.release_notes(CHANGELOG, "0.3.9"), "### Added\n\n- Budgets")
		with self.assertRaises(SystemExit):
			release_status.release_notes(CHANGELOG, "0.4.0")


if __name__ == "__main__":
	unittest.main()
