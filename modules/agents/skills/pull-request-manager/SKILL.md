---
name: pull-request-manager
description: Track and manage the project's branches and PRs. Use when asked to update, sync or list the project's PRs, branches or worktrees, or to add a branch or PR to the tracker.
---

Files live in `$REPORTS/pull_requests/`:

- `branches.yaml`: hand-edited; `pull-request-tracker` never writes it. Add or regroup branches here.

  ```yaml
  topics:
    - name: <topic>
      branches:
        <branch>: <pr number>   # leave empty until the PR exists
        <branch>: {pr: <pr number>, skip_dev: true}   # tracked, but kept out of the dev branch
  ```

- `pull_requests.md`: generated. Each topic lists `<state glyph> [#N](url) Title`, then a
  Worktrees table of branch, PR, worktree path and notes link.
- `<branch>.md`: the PR title and body between `<!-- pr-description:start -->` and
  `<!-- pr-description:end -->` are owned by `pull-request-tracker`; keep notes below that block.

Sync with `pull-request-tracker` from any worktree of the project:

- `--force-sync-desc`: overwrite description blocks that differ from GitHub. Pass it only when
  the user asks.
- Exits 1 when it prints any `FLAG:` line (yaml inconsistencies, PR/branch mismatches,
  description drift, failed `gh` calls). Report every `FLAG:` line to the user.

## Dev and experiments branches

`git-manager` (run `git-manager --help`) manages two branches built from `branches.yaml`:

- `$DEV_BRANCH` (`<user>-<project>` or `<user>/<project>`): `origin/main` with every listed branch
  merged in, except those marked `skip_dev: true`. Working branches are `$DEV_BRANCH_<task>`. Notes
  files replace `/` with `-`.
- `$DEV_BRANCH-experiments`: experiment configs. It only gains commits, never has a worktree, and
  records the dev tip of each run as a second parent.

| Command | Does |
| --- | --- |
| `git-manager list [git log args]` | `git log --graph` of the listed branches beyond `origin/main`, then each branch's PR, topic, worktree, how far behind main, push state and whether the dev branch has it |
| `git-manager build-dev` | fetch `origin/main` and rebuild the dev branch, merging in `branches.yaml` order. On a conflict it prints a `FLAG:` with the files and leaves the dev branch unchanged; fix it by rebasing the branch onto `origin/main` (ask first). |
| `git-manager switch [<suffix>]` | `cd` to the worktree of `$DEV_BRANCH_<suffix>`, or of the dev branch without a suffix |
| `git-manager switch experiments` | detach the dev worktree at the experiments tip, for launching runs |
| `git-manager experiments [add]` | show the experiments branch; `add` moves config commits made on the dev branch onto it. They may only touch `$EXPERIMENT_PATHS` (colon-separated). |
