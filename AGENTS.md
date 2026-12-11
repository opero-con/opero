# Opero AI Working Rules

This is the single source of truth for app-specific AI-tool rules in this
repository. Other conventional instruction filenames in this repo are aliases
of this file.

## Git attribution (always)

- No product names, generated-with / made-with footers, or product
  `Co-authored-by` trailers in commits, PR titles, PR bodies, or branch names.
- Author commits as the repo owner. Match `git log origin/main`.
- After `gh pr create` or `gh pr edit`, run `gh pr view --json title,body` and
  strip any injected footer before finishing.

Bench-wide operational rules still come from
`../../AGENTS.md`.

## Rule Precedence

- Follow the user-level `AGENTS.md`, when present, for shared defaults and routing.
- Follow `../../AGENTS.md` for bench-wide
  operational rules.
- This file adds Opero-specific workflow, release, build, and versioning
  rules.
- If this file conflicts with the bench file on site resolution, housekeeping
  command order, or reporting, the bench file wins unless it explicitly grants
  an exception.

---

## Git Workflow

This repo uses **GitHub Flow** — `main` is the primary integration branch and targets Frappe v16.
`maintenance/v15` preserves the former v15 revision for legacy v15 installations.

New development and validation target v16. Do not install or migrate v16 `main`
on a v15 bench; keep a checkout serving v15 on `maintenance/v15`. When syncing
main after a merge, use a v16 worktree rather than changing the app checkout of a
running v15 bench. Keep `fix/v16-compatibility` until the separately approved
production source switch is verified; consolidation merge alone does not
permit deleting that live-source branch.

**For every piece of work:**

```bash
git checkout main
git pull origin main
git checkout -b feat/<short-description>   # or fix/, chore/, etc.
```

Work on the branch, then:

```bash
git push origin feat/<short-description>
gh pr create --base main
```

Merge the PR on GitHub, then delete the feature branch (remotely and locally).

**Rules:**
- Never push directly to `main` — always use a PR, no exceptions
- Always branch off the latest `main`
- If `main` has moved while working, rebase before opening the PR: `git rebase origin/main`
- PRs must be opened in **ready-to-merge** (open) status — never draft
- Delete feature branches after merge

---

## Pull Request Naming

- Do not include `codex`, `claude`, `ai`, or any AI-assistant name in pull request titles.
- Use product/feature-focused PR titles only.
- Pull request titles must align with the branch naming convention in `CONTRIBUTING.md`.
- If the branch uses `feat/`, `fix/`, `chore/`, or `refactor/`, use the same change type in the PR title, for example `fix/login-timeout` -> `fix: prevent login timeout loop`.
- After `gh pr create` or `gh pr edit`, run `gh pr view --json title,body` and strip any injected footer before finishing.
- The PR text workflow (repokit's `attribution` action) strips tool-name footers and `Co-authored-by` trailers from PR title/body, and fails if commit messages still contain them.

## Public site

Opero Site DocTypes load and publish Markdown in `opero-con/opero-content`. Set `opero_content_github_token` in `site_config.json` (optional `opero_content_repo`, `opero_content_base_branch`). Desk sidebar: Opero › Site Content. Each queued record has a Deploy button that deploys only that record (its file, media, and any old file its rename left) after a review; other pending changes stay queued. Deploy Center opens with one status line: website up to date (when and by whom), building (and which deploy the website still shows), or failed, with the first error from the build log, what the website still shows, and Rebuild, which runs that build again on GitHub. Below it, To deploy is one table of title (links to the record; the path is the tooltip), type and change (Publish, Update, Unpublish, Remove), unticked by default with a Select all box; Changes on a row opens its diff and a Load from website link for content files; search appears past 15 rows. The primary button reads Deploy and the number ticked, and deploys only the ticked files (plus the other half of a rename) after a confirmation that names each change, or counts them past ten. History shows the last three deploys (Show more for the rest) and refreshes every 30 seconds while one is building. The menu holds Check GitHub again and Load all from website. Loading one file replaces only that record and keeps the other pending changes; use it when a file was edited directly on GitHub, before anyone deploys. Load upserts by slug and does not delete extra employees or stakeholders; an Enterprises or Partners file matches a stakeholder by slug or name and adds that role and listing. Publications have `PUB-#####` IDs independent of the title; the slug is the website URL, unique, generated from the title with -2, -3 for duplicate titles, and fixed while the publication is live. Cubenet uses the Publish checkbox (`show_on_website`) on Publication and Employee, and on each Stakeholder website listing; website status is the title pill, not a form field (Employee HR status and the enterprise lifecycle Status remain separate). A stakeholder has one Type, for what it is (such as Utility), and Roles, for what it is to Opero (ADR-0024). It gets one listing per website section its roles give (Enterprise → `content/enterprises/`, Partner → `content/partners/`); each listing publishes on its own and is its own Deploy Center file, and a role with a live listing stays until that listing is unpublished and deployed (ADR-0023). The desk Enterprises and Partners links open the Stakeholder list filtered by role. Home Page, Privacy policy, and Site Settings are always on-site and have no checkbox. Statuses: Draft (not on the site: never live, or taken down), To publish, To update, Published, To unpublish. Ticking Publish queues To publish, or To update when the record is already live (including re-ticking To unpublish). Unticking a live record queues To unpublish; otherwise it returns to Draft. Always-on singles go to To update on Desk save so the pill matches Deploy Center. After a deploy succeeds (or finds the public site already up to date), the deployed records move from To publish and To update to Published and from To unpublish to Draft; records not deployed keep their status. Drafts keep the live GitHub file unchanged. Load from GitHub marks live files Published and inactive employees and stakeholder listings Draft. New publications, employees, and stakeholder listings start as Draft so Cubenet can edit without pushing. Saving a publication whose body is empty and whose summary has several paragraphs moves them into the body and keeps the first paragraph as the summary; Load from website leaves summaries as they are. Employee website profiles use the standard Employee image by default and can opt into a separate portrait. Deploy commits to `main`; cubenet is the approval. Each deploy then shows its website build as Building, Live, or Failed: every five minutes a scheduler job reads that `opero-content` commit's `deploy.yml` workflow run, stores the first error line of a failed run as the deploy's failure reason, and alerts the deployer through Notification Log with that reason. Token needs Contents read/write and Actions read/write (Rebuild re-runs the workflow) on `opero-content`; fine-grained tokens cannot be granted Checks, and it needs no Pull requests. Do not put the token in git.


---

## Secrets and Bank Data

This repository is public. Anything pushed, even to a branch, should be treated as published.

- Never commit tokens, keys, passwords, `site_config.json` values, or `.env` files. Credentials live in Password fields or site config on the site.
- Never commit real bank or payment data: no real Wise (or other provider) API responses, statements, exports, IBANs, account numbers, counterparty names, or amounts. Tests and docs use made-up data and the example IBANs allowed in `.gitleaks.toml`.
- gitleaks enforces this with `.gitleaks.toml`: repokit's `secrets` pre-commit hook blocks the commit, and the `secrets` job in the Checks workflow scans the full history. GitHub secret scanning and push protection are on for the repository.
- Never bypass the checks (`--no-verify`, allowlisting a real value). If a real value is committed, stop and tell the repo owner before pushing; once pushed, treat the credential as exposed and rotate it.

---

## Real-site data

Keep anything that identifies a real site's people, companies or records out of the repository and out of published text: code, tests, fixtures, docs, `CHANGELOG.md`, ADRs, commit messages, branch names, PR titles and bodies, and GitHub Release notes.

- Not allowed: names of staff, customers, suppliers or partner companies; personal or staff email addresses; phone, tax or ID numbers; real document IDs (timesheets, projects, employees); live hostnames; amounts, counts or other figures read from a live site.
- Allowed: the organisation's own public name and website URL where code needs them.
- Use invented stand-ins: made-up names, `example.com` or `*.test` addresses, placeholder IDs. Describe bugs by behaviour ("timesheets on projects that do not track costs could not be submitted"), not by the record or customer that hit them. Real record links go in chat only.
- Data that a site needs at runtime belongs on the site (records, Select options set through Customize Form), not in the app.
- repokit's `identifiers` check enforces this from a private pattern list that is never committed: locally from `~/.config/identifiers/opero` through the pre-commit and commit-msg hooks (`pre-commit install` sets up both), and in CI from the `IDENTIFIER_PATTERNS` secret on every PR's changes, commit messages, title and body. It prints only locations. Add a pattern to both when a new identifier turns up.
- If one is found after pushing, rewrite the unmerged commits and edit the PR or release text; merged history can only be purged by GitHub Support, so tell the repo owner.

---

## Commit Style

```
type: short description
```

Types: `feat`, `fix`, `bump`, `chore`, `refactor`, `docs`

No `--no-verify`. No co-author lines — never add `Co-Authored-By` or any AI tool attribution to commits.

---

## Versioning

`opero/__init__.py` (`__version__`) tracks the last git tag. Stay on the `0.x.y` patch track. Desk asset URLs cache-bust on this version, so a deploy picks up new JS/CSS only when the version changed.

Releases follow repokit's [Release cadence](https://github.com/pnwilly/repokit#release-cadence): at most one a day.

- Every PR adds its notes to `CHANGELOG.md` under `## Unreleased` (`### Added`, `### Changed`, `### Removed`, `### Fixed`).
- The last PR to merge on a day with unreleased work ends with `bump: version X`. A second release the same day is only for a fix to a production blocker.
- The bump commit sets `__version__` and renames `## Unreleased` to `## X — <date>`. Each version number is used once.
- Keep the bump last: when work is added to the PR after it, rebase the bump to the end and push with `--force-with-lease`, only before merge. Check the PR is still open (`gh pr view <n> --json state`) immediately before pushing to it, and confirm it merged before deleting its branch.

The Checks workflow's **release-status** job writes the unreleased code lines, new patches and verdict to the job summary; it never fails the build.

When a push to `main` changes `__version__`, the **Tag Release** workflow creates the lightweight tag `v<version>`. GitHub Releases stay under the repo owner's account, never the workflow's; the workflow summary prints the command:

```bash
gh release create v<version> --title "v<version>" --notes "$(uvx --from git+https://github.com/pnwilly/repokit repokit-release --notes <version>)"
```

If the workflow could not tag, tag the merge commit by hand (`git tag v<version> <sha>` and `git push origin v<version>`) and fix its permissions.

---

## After Code Edits (Local Testing)

After editing code and before committing, apply changes to the local site so you can verify them. Do not stop at code edits — always run and report the result.

### Site selection
- Do not hardcode a site name in commands.
- Resolve the site in this order:
  1. Use the explicit site provided by the user.
  2. Otherwise use `sites/currentsite.txt` if present and non-empty.
  3. Otherwise default to `127.0.0.1`.

### Required sequence

1. **Migrate** — run when Python/backend code changed (or when uncertain):
   ```bash
   bench --site <site> migrate
   ```

2. **Clear cache** — always run:
   ```bash
   bench --site <site> clear-cache
   ```

3. **Build assets** — run when JS/CSS changed:
   ```bash
   bench build --app opero
   ```

4. **Restart** — always run:
   ```bash
   bench restart
   ```

### Completion rule
In the final response, explicitly confirm each command was run and whether it succeeded or failed. If any command fails, include the failing command and the exact error summary.

### Relationship To Bench Rules
- This file is the canonical source for app-specific AI-tool operating rules in
  this repo.
- Bench-wide operational rules still come from
  `../../AGENTS.md`.

---

## Post-Merge

After a PR merges to `main`:

1. Sync local main (`git fetch --prune`, fast-forward). Never push to `main`.
2. Delete the topic branch locally and on origin.
3. Run the post-landing scan and targeted tests.
4. Confirm the Tag Release workflow tagged any version the merge set, then publish its GitHub Release under the owner's account (see Versioning).
