"""Tests for check_identifiers.py; run with `python -m unittest discover -s .github/scripts`."""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
	"check_identifiers", Path(__file__).with_name("check_identifiers.py")
)
check_identifiers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_identifiers)

PATTERNS = "# invented\nAcme Example\n\n[a-z]+@corp\\.test\n"


class TestCheckIdentifiers(unittest.TestCase):
	def setUp(self):
		with patch.dict(os.environ, {"IDENTIFIER_PATTERNS": PATTERNS}):
			self.patterns = check_identifiers.load_patterns()

	def test_patterns_skip_comments_and_blanks_and_ignore_case(self):
		self.assertEqual(len(self.patterns), 2)
		self.assertTrue(self.patterns[0].search("ACME EXAMPLE"))

	def test_patterns_come_from_the_file_when_the_variable_is_empty(self):
		with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as file:
			file.write(PATTERNS)
		environment = {"IDENTIFIER_PATTERNS": "", "IDENTIFIER_PATTERNS_FILE": file.name}
		with patch.dict(os.environ, environment):
			self.assertEqual(len(check_identifiers.load_patterns()), 2)
		os.unlink(file.name)
		with patch.dict(os.environ, environment):
			self.assertEqual(check_identifiers.load_patterns(), [])

	def test_only_added_lines_are_reported_with_their_new_line_numbers(self):
		diff = "\n".join(
			[
				"+++ b/opero/tests/test_a.py",
				"@@ -3,2 +10,3 @@",
				"-old Acme Example line",
				"+clean line",
				"+mail = 'ann@corp.test'",
				"+++ b/docs/b.md",
				"@@ -0,0 +1 @@",
				"+Acme Example",
			]
		)
		self.assertEqual(
			check_identifiers.added_line_matches(diff, self.patterns),
			["opero/tests/test_a.py:11", "docs/b.md:1"],
		)

	def test_text_reports_line_locations_without_the_match(self):
		found = check_identifiers.matching_lines(
			"Fix totals\n\nSeen at Acme Example", self.patterns, "PR body"
		)
		self.assertEqual(found, ["PR body:3"])

	def test_commit_message_ignores_git_comment_lines(self):
		with tempfile.NamedTemporaryFile("w", delete=False) as file:
			file.write("fix: totals\n# Acme Example in a git comment\n")
		self.assertEqual(check_identifiers.find(["--commit-msg", file.name], self.patterns), [])
		os.unlink(file.name)

	def test_commit_message_defaults_to_the_one_being_committed(self):
		with tempfile.NamedTemporaryFile("w", delete=False) as file:
			file.write("fix: totals\n\nSeen at Acme Example\n")
		with patch.object(check_identifiers, "git", return_value=f"{file.name}\n") as git:
			self.assertEqual(check_identifiers.find(["--commit-msg"], self.patterns), ["commit message:3"])
		git.assert_called_once_with("rev-parse", "--git-path", "COMMIT_EDITMSG")
		os.unlink(file.name)


if __name__ == "__main__":
	unittest.main()
