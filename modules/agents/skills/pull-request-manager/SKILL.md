---
name: pull-request-manager
description: Track and manage the project's branches and PRs.
---

# Pull request manager
## Commands
`git-manager --help` lists every command; `git-manager <command> --help` gives details.

### Command: `git-manager sync`

Inputs:
- `branches.yaml`: track branches and pull requests in following format.

  ```yaml
  topics:
    - name: <topic>
      branches:
        <branch>:
          description: <one line>   # optional
          pull_request: <pr number> # optional, leave out until the PR exists
          skip_dev: true            # optional, tracked but kept out of the dev branch
  ```
Outputs:
- `pull_requests.md`: Lists branch, description, PR, worktree paths and link to pr notes.
- `<branch>.md`: Description pulled form github.

Args:
- `--force-sync-desc`: overwrite description blocks that differ from GitHub. Pass it only when
  the user asks.

Comments:
- This command can be used from any associated worktree, and supports two branch name formats
  - `<user>-<project>`
  - `<user>/<project>`
- If `git-manager sync` exits with status 1, report every `WARN:` line to the user.

### Command: `git-manager list`

Inputs:
- `branches.yaml`, `$DEV_BRANCH`.

Outputs:
- `git log --graph` of the listed branches beyond `origin/main`, then per branch: topic,
  description, PR, worktree, commits behind main, push state, and whether the dev branch has it.

Args:
- Extra args are passed to `git log`.

### Command: `git-manager build-dev`

Run `git-manager build-dev` with `$DEV_BRANCH` set. The command builds a fresh
snapshot by merging eligible local branches from `$REPORTS/pull_requests/branches.yaml`
onto `origin/main`. It skips branches marked `skip_dev: true`, missing local branches,
branches outside the project, and branches already on main.

Dev records the resulting tree in one commit with its previous tip as the first
parent. The commit message lists the input branches and their commit IDs. Changes
from a removed branch or a direct commit on dev stay in history and appear in the
new snapshot only if they are present in the current inputs.

Keep project configs on `$DEV_BRANCH_config` and list it in `branches.yaml` like
any other working branch. With a worktree for it, `git-manager switch config`
selects that worktree.

On a merge conflict the command prints an `ERROR:` with the affected files and
leaves the dev branch unchanged. Ask before rebasing a branch to resolve a conflict.
