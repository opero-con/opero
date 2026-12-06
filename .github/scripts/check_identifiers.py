"""Block identifiers of real sites (people, companies, document IDs, hostnames) from the repository.

Patterns are private and never committed: one case-insensitive regex per line, read from
IDENTIFIER_PATTERNS (CI secret), else the file in IDENTIFIER_PATTERNS_FILE, else
~/.config/opero/identifiers. Only locations are printed, never the patterns or the matched text.

Usage: check_identifiers.py --staged             added lines in the staged diff
       check_identifiers.py --commit-msg [FILE]  a commit message, by default the one being committed
       check_identifiers.py --range BASE HEAD    added lines and commit messages in BASE..HEAD
       check_identifiers.py --text NAME          stdin, reported as NAME (PR title and body)
"""

import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_FILE = Path.home() / ".config" / "opero" / "identifiers"


def load_patterns() -> list[re.Pattern]:
	text = os.environ.get("IDENTIFIER_PATTERNS", "")
	if not text.strip():
		path = Path(os.environ.get("IDENTIFIER_PATTERNS_FILE") or DEFAULT_FILE)
		text = path.read_text() if path.is_file() else ""
	lines = (line.strip() for line in text.splitlines())
	return [re.compile(line, re.IGNORECASE) for line in lines if line and not line.startswith("#")]


def matching_lines(text: str, patterns: list[re.Pattern], name: str) -> list[str]:
	return [
		f"{name}:{number}"
		for number, line in enumerate(text.splitlines(), 1)
		if any(pattern.search(line) for pattern in patterns)
	]


def added_line_matches(diff: str, patterns: list[re.Pattern]) -> list[str]:
	"""Locations of matching added lines in a `git diff -U0`."""
	found, path, number = [], "", 0
	for line in diff.splitlines():
		if line.startswith("+++ "):
			path = line[6:] if line.startswith("+++ b/") else line[4:]
		elif hunk := re.match(r"@@ -\S+ \+(\d+)", line):
			number = int(hunk[1])
		elif line.startswith("+"):
			if any(pattern.search(line[1:]) for pattern in patterns):
				found.append(f"{path}:{number}")
			number += 1
	return found


def git(*args: str) -> str:
	return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def find(args: list[str], patterns: list[re.Pattern]) -> list[str]:
	match args:
		case ["--staged"]:
			return added_line_matches(git("diff", "--cached", "-U0", "--no-color"), patterns)
		case ["--commit-msg"]:
			return find(["--commit-msg", git("rev-parse", "--git-path", "COMMIT_EDITMSG").strip()], patterns)
		case ["--commit-msg", path]:
			message = "\n".join(
				line for line in Path(path).read_text().splitlines() if not line.startswith("#")
			)
			return matching_lines(message, patterns, "commit message")
		case ["--range", base, head]:
			found = added_line_matches(git("diff", "-U0", "--no-color", f"{base}...{head}"), patterns)
			for sha in git("rev-list", f"{base}..{head}").split():
				found += matching_lines(git("log", "-1", "--format=%B", sha), patterns, f"commit {sha[:7]}")
			return found
		case ["--text", name]:
			return matching_lines(sys.stdin.read(), patterns, name)
	raise SystemExit(__doc__)


def main():
	patterns = load_patterns()
	if not patterns:
		print("check_identifiers: no patterns configured; skipped")
		return
	found = find(sys.argv[1:], patterns)
	if found:
		print("Identifiers of a real site found (use invented names, example.com, placeholder IDs):")
		print("\n".join(f"  {location}" for location in found))
		raise SystemExit(1)


if __name__ == "__main__":
	main()
