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

## Dev branch

`$DEV_BRANCH` (`<user>-<project>` or `<user>/<project>`) is `origin/main` with every listed branch
merged in; working branches are named `$DEV_BRANCH_<task>`. Notes files replace `/` with `-`.

- `dev-branch-tree`: the listed branches as a stack tree, with their commits beyond `origin/main`, PR,
  topic, worktree, how far behind main they are, push state, and whether the dev branch has them.
- `dev-branch-build`: fetch `origin/main` and rebuild the dev branch from it, merging branches in
  `branches.yaml` order. On a merge conflict it prints a `FLAG:` with the files and leaves the dev
  branch unchanged. Fix it by rebasing the branch onto `origin/main`. Ask first.
