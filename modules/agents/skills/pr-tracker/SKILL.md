---
name: pr-tracker
description: Refresh the current project's pull request summary (pull_requests.md) and per-branch PR description notes from the hand-edited branches.yaml. Use when asked to update, sync or list the project's PRs, branches or worktrees.
---

Run `pr-tracker` from any worktree of the project. It reads
`$REPORTS_ROOT/<project>/pull_requests/branches.yaml` (`pr-tracker --help` shows its format)
and writes `pull_requests.md` and `<branch>.md` beside it.

- Edit `branches.yaml` by hand to add or regroup branches; the script never writes it.
- Keep notes below the description block of a `<branch>.md`; the block is owned by the script.
- Report every `FLAG:` line to the user. Only pass `--force-sync_desc` when they ask to
  overwrite local descriptions with GitHub's.
