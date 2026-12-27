---
title: "Runtime GitHub Settings Checklist"
last_verified: "2026-12-26"
api_version: "1.0"
status: current
owner: "platform-team"
---
# Runtime GitHub Settings Checklist

This document lists the manual GitHub UI settings that should be configured for
`aindy-runtime`.

These settings are not stored in git and must be recreated in GitHub after the
repo split.

> **Re-verified 2026-12-26** against the GitHub API (`gh api repos/Masterplanner25/aindy-runtime`
> and `.../branches/main/protection`). The recommendations below date from the 2026-05-17 split.
> The repo has diverged from them on purpose: there are twelve required checks, not four, and
> no approval requirement, because there is one maintainer. The settings actually applied are in
> **Current State**, and corrections are marked inline. Re-read the API before relying on this:
> settings change without a commit.

## Current State (*added 2026-12-26*)

**Repository**

| Setting | Value |
|---|---|
| Visibility | **public**, so never describe an unfixed security problem in an issue, PR or doc |
| Default branch | `main` |
| Merge methods | squash, merge commit and rebase all allowed; squash title = PR title |
| Auto-merge | allowed |
| Delete head branches on merge | on |

**Branch protection on `main`**

| Setting | Value |
|---|---|
| Required status checks | twelve, `strict: true` (branch must be up to date) |
| Enforce for admins | on |
| Required pull request reviews | **not configured** |
| Conversation resolution, linear history, signed commits | off |
| Force pushes, deletions | blocked |

Direct pushes to `main` are still refused. Every commit must have passed the required checks,
and admins get no exemption. In practice that means every change lands through a PR.

The twelve required checks:

- `Runtime Lint`
- `Runtime Docs Validation`
- `Runtime Contracts`
- `Native Crate Build (Rust)`
- `Integration Tests (PostgreSQL + Redis)`
- `Platform UI Build`
- `Runtime Package Build`
- `Install Smoke Test`
- `pip-audit (OSV)`
- `Boot Smoke — Linux / Python 3.11`
- `Upgrade Path — previous release → this build`
- `Negative control — the guard must detect drift`

[`CI_OWNERSHIP.md`](./CI_OWNERSHIP.md) maps each check to its workflow. A new required check must
have no `paths:` filter and no job-level `if:`. A filtered required check never reports, so it
blocks every PR it skips.

**Actions and environments**

| Setting | Value |
|---|---|
| Default `GITHUB_TOKEN` permissions | read; workflows may not approve PRs |
| `production` environment | required reviewers. `publish.yml`'s PyPI job waits here for release approval |
| `testpypi` environment | no protection rules |

**Security**

| Setting | Value |
|---|---|
| Private vulnerability reporting | **on**. `SECURITY.md` sends reporters to it, so turning it off breaks the reporting path |
| Secret scanning + push protection | on |
| Dependabot alerts + security updates | on (version updates: `.github/dependabot.yml`) |
| `CODEOWNERS` | present (`@Masterplanner25`). It is informational only, because reviews are not required |

## Branch Baseline

Recommended baseline:

- default branch: `main`
- protect branch: `main`

The current runtime workflows are designed around `push` and `pull_request`
events on `main`.

## Recommended Branch Protection

In GitHub:

- Settings -> Branches -> Add branch protection rule
- branch name pattern: `main`

Recommended protections:

- require a pull request before merging: enabled
- required approvals: `1`. *Not applied (2026-12-26):* there is one maintainer, and GitHub
  does not let an author approve their own PR, so this would block every merge.
- dismiss stale pull request approvals when new commits are pushed: enabled (moot without approvals)
- require conversation resolution before merging: enabled. *Not applied (2026-12-26).*
- require status checks to pass before merging: enabled
- restrict direct pushes to `main`: enabled

Recommended required status checks. *Corrected 2026-12-26:* the original four are now twelve.
See **Current State** above.

- `Runtime Lint`
- `Runtime Docs Validation`
- `Runtime Contracts`
- `Runtime Package Build`

Do **not** require:

- `Runtime Release Staging`

That workflow is manual-only (`workflow_dispatch`) and is not intended to block
normal merges.

## Merge Policy

Recommended:

- allow squash merge: enabled
- allow merge commit: disabled. *Not applied (2026-12-26):* all three methods are allowed.
- allow rebase merge: optional, team preference

Reasoning:

- squash merge keeps runtime history cleaner for packaging and release review
- merge commits are not needed for the current runtime repo workflow model

## Optional Stronger Settings

These are reasonable if the team wants a stricter governance posture:

- require linear history: enabled
- require signed commits: enabled if the team already uses signed commits
- allow auto-merge: enabled
- automatically delete head branches: enabled
- require approval of the most recent reviewable push: enabled

Only enable these if they match how the team actually works; they are not
required by the current runtime workflow design.

## Actions / Workflow Settings

Recommended GitHub repo settings:

- GitHub Actions: enabled
- workflow permissions: read repository contents unless a future workflow needs
  write access (applied; `publish.yml` raises its own permissions per job)
- a `production` environment with required reviewers, which gates the PyPI publish
  (*added 2026-12-26*). If the environment or its job name changes, the app's release
  watcher has to be told.
- fork pull request approval policy: set according to org policy

## First-Run Note

GitHub only lets branch protection require status checks that have already run
at least once on the repository.

Recommended sequence:

1. push `.github/workflows/runtime-ci.yml` to `main`
2. let `Runtime CI` run once successfully
3. configure the required status checks listed above

The same applies to a new required check today: it must report once before it can be required.
A workflow triggered by `pull_request` runs on its own PR, but a `push`-only one does not.
