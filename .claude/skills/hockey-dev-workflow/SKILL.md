---
name: hockey-dev-workflow
description: The branch, check, commit and pull request routine for changes to the hockey stats repo. Use this whenever the user asks to commit, push, open a PR, start a new change or branch, clean up after a merged PR, or run the checks before finishing. Also use it when a change touches both the Python code and the web app, because the checks differ between them. Covers worktrees, the test and build commands, the commit trailers and the PR body the repo expects.
---

# Development routine for the hockey stats repo

This routine keeps each change on its own branch, with its checks run and its commit message and PR body in the repo's format. The order matters: commit locally, then ask before anything leaves the machine.

## 1. Start a change on its own branch

Start from an up-to-date `main`. Use a worktree when another change is in progress, so the work never mixes:

```bash
git fetch origin && git worktree add ../hockey_stats-<name> -b <name> origin/main
cd ../hockey_stats-<name>/web && npm ci          # each worktree needs its own node_modules
```

For a small change on a clean tree, a plain `git checkout -b <name> main` is enough.

## 2. Work test first

The rules are in `.claude/rules/engineering.md`: a failing test first (`tests/test_<module>.py` for Python; `*.test.ts` next to the component for pure logic), then the least code that passes, then the refactor. A bug fix starts with a test that reproduces it. Keep SQL in `db.Store`, and add a migration (numbered, no gaps) for any change that must run once.

## 3. Run the checks before you commit

Run the ones that match what you touched. From the repo root, with the venv:

```bash
.venv/bin/python -m pytest tests -q                      # Python: always, when any .py file changed
cd web && npx vitest run src && npm run lint && npm run build && cd ..   # web: when anything in web/ changed
.venv/bin/python api.py menu | diff -q - web/src/generated/menu.json   # when leagues or stages changed; regenerate with > if it differs
```

Notes that have caught people out:
- `npm test` runs the Vitest unit tests. The Playwright specs are separate: `npm run e2e`, against a running frontend (see `visual-check`).
- A layout or table change is not verified until it is looked at in a browser: run the `visual-check` skill.
- If you changed a convention or a command, update CLAUDE.md in the same commit.

## 4. Commit locally

Commit only when the user asks, or when they have asked for the whole change to be finished. Stage files by name, never `git add -A` if anything else is in the tree, and never stage `.env`, `keys/`, `*.tfvars` or other secrets.

The message is an imperative subject line that says what changed and why, with a body when the reason is not obvious. End it with these trailers (the user's session link is in the session):

```
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/<session id>
```

## 5. Push and open the PR only after asking

Pushing and opening a PR are outward-facing: confirm first, naming the branch and the base branch (`main`). After a yes:

```bash
git push -u origin <name>
gh pr create --base main --title "<short description>" --body-file <body.md>
```

Fill in `.github/pull_request_template.md`: the description, the type of change, the checklist (tick only what was really run, and say what was not, such as the Docker build), and notes for the reviewer. End the body with a blank line, then `🤖 Generated with [Claude Code](https://claude.com/claude-code)`, a blank line, then the session link.

## 6. After the PR is merged

Only when the user says it merged. Remove the worktree and the branch, and fast-forward `main`:

```bash
git worktree remove ../hockey_stats-<name> && git branch -d <name>
git checkout main && git pull --ff-only origin main
git push origin --delete <name>                          # only if the remote branch is still there
```

## Reporting

Report each check with its result (the number of tests, lint clean or not, build compiled). If a check was not run, or fails, say so with the output. Do not say "the tests pass" about a suite you did not run.
