"""Report what is unreleased since the last version tag and whether the batch is due a release.

Usage: release_status.py            write the report to stdout and the CI job summary
       release_status.py --notes X  print the CHANGELOG section of version X, for the GitHub Release
"""

import os
import re
import subprocess
import sys

CODE_LINES_DUE = 200
NOT_CODE = (":!opero/tests", ":!*.md", ":!opero/data")
VERSION_FILE = "opero/__init__.py"
PATCHES_FILE = "opero/patches.txt"
CHANGELOG = "CHANGELOG.md"
UNRELEASED = "## Unreleased"


def git(*args: str) -> str:
	return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def count_code_lines(numstat: str) -> int:
	"""Added plus removed lines from `git diff --numstat`; binary files count as none."""
	total = 0
	for row in numstat.splitlines():
		added, removed, _ = row.split("\t", 2)
		if added != "-":
			total += int(added) + int(removed)
	return total


def new_patches(patches_diff: str) -> list[str]:
	"""Patch entries added to patches.txt, from its `git diff -U0`."""
	added = (
		line[1:].strip()
		for line in patches_diff.splitlines()
		if line.startswith("+") and not line.startswith("+++")
	)
	return [line for line in added if line and not line.startswith(("[", "#"))]


def is_release_due(code_lines: int, patches: list[str]) -> bool:
	return code_lines >= CODE_LINES_DUE or bool(patches)


def top_heading(changelog: str) -> str:
	return next((line.strip() for line in changelog.splitlines() if line.startswith("## ")), "")


def changelog_issue(changelog: str, version: str, bumped: bool, code_lines: int) -> str:
	"""What the changelog is missing for this state, or an empty string."""
	heading = top_heading(changelog)
	if bumped and not heading.startswith(f"## {version} "):
		return f"The top CHANGELOG heading is `{heading}`; the bump should rename `{UNRELEASED}` to `## {version} — <date>`."
	if not bumped and code_lines and heading != UNRELEASED:
		return f"Add this change's notes under `{UNRELEASED}` in CHANGELOG.md."
	return ""


def summary(
	tag: str, version: str, code_lines: int, patches: list[str], commits: int, issue: str = ""
) -> str:
	if version != tag.removeprefix("v"):
		verdict = f"Releases v{version}; the tag is created when this reaches main."
	elif is_release_due(code_lines, patches):
		verdict = "Release due: add `bump: version X` as the last commit of this PR. One bump is one release, however large the batch."
	else:
		verdict = f"No release needed yet; changelog notes go under `{UNRELEASED}`."
	text = (
		f"### Release\n\nSince {tag}: {code_lines} code lines (tests, Markdown and opero/data excluded), "
		f"{len(patches)} new patches, {commits} commits.\n\n{verdict}\n"
	)
	return text + (f"\n{issue}\n" if issue else "")


def release_notes(changelog: str, version: str) -> str:
	"""The body of the `## <version>` section, for the GitHub Release."""
	match = re.search(rf"^## {re.escape(version)} .*?\n(.*?)(?=^## |\Z)", changelog, re.MULTILINE | re.DOTALL)
	if not match:
		raise SystemExit(f"No CHANGELOG section for {version}")
	return match[1].strip()


def report() -> str:
	tag = git("describe", "--tags", "--abbrev=0", "--match", "v*")
	version = re.search(r'__version__ = "([^"]+)"', git("show", f"HEAD:{VERSION_FILE}"))[1]
	code_lines = count_code_lines(git("diff", "--numstat", tag, "HEAD", "--", ".", *NOT_CODE))
	patches = new_patches(git("diff", "-U0", tag, "HEAD", "--", PATCHES_FILE))
	commits = int(git("rev-list", "--count", "--no-merges", f"{tag}..HEAD"))
	bumped = version != tag.removeprefix("v")
	issue = changelog_issue(git("show", f"HEAD:{CHANGELOG}"), version, bumped, code_lines)
	return summary(tag, version, code_lines, patches, commits, issue)


def main():
	if sys.argv[1:2] == ["--notes"]:
		print(release_notes(git("show", f"HEAD:{CHANGELOG}"), sys.argv[2]))
		return
	text = report()
	print(text)
	if os.environ.get("GITHUB_STEP_SUMMARY"):
		with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as file:
			file.write(text)


if __name__ == "__main__":
	main()
