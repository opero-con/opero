# Contributing to Opero

## Git Workflow

This repo uses **GitHub Flow**. `main` is the integration branch and targets Frappe v16.
`maintenance/v15` preserves the former v15 revision for existing v15 installations;
do not install v16 `main` on a v15 bench. New development targets `main`.

### Starting work

```bash
git checkout main
git pull origin main
git checkout -b feat/my-feature
```

Use a descriptive branch name prefixed with the type:

| Prefix | Use for |
|---|---|
| `feat/` | New functionality |
| `fix/` | Bug fixes |
| `chore/` | Maintenance, deps, config |
| `refactor/` | Code changes with no behaviour change |

### Committing

```bash
git add <specific files>
git commit -m "feat: short description of what changed"
```

Keep commits focused. One logical change per commit.

### Checks

CI runs ruff lint and format checks on every pull request, and both must pass before merging. Run them locally first, with the ruff version pinned in `.pre-commit-config.yaml`:

```bash
uv run --with ruff==0.8.1 ruff check .
uv run --with ruff==0.8.1 ruff format --check .
```

Or install the hooks once with `pre-commit install`, and they run on every commit.

### Opening a PR

```bash
git push origin feat/my-feature
gh pr create --base main
```

Before opening the PR, if `main` has moved since you branched:

```bash
git fetch origin
git rebase origin/main
```

### After merge

Delete the feature branch:

```bash
git push origin --delete feat/my-feature
git branch -d feat/my-feature
```

## Rules

- Never push directly to `main`
- Never commit secrets or `.env` files
- Never commit real bank or payment data (API responses, statements, IBANs, names, amounts). Use made-up data and the example IBANs in `.gitleaks.toml`. The gitleaks pre-commit hook and the `secrets` CI job enforce this; see `AGENTS.md`.

## Versioning

See `CLAUDE.md` for the versioning and release policy (when to bump, tag, and cut a release). Do not duplicate those rules here.

## Deployment

After merging to `main`:

```bash
bench --site <site> migrate
bench --site <site> clear-cache
bench restart
```
