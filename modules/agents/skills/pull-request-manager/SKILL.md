# Pull request manager
---
- name: pull-request-manager
- description: Track and manage the project's branches and PRs.
- instructions: Use when asked to list project's branches or worktrees or PRs.
---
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
  - <name_format_with_hyphen>
  - <name_format_with_slash>
- If this code exists with error code 1, then report every `ERROR:` line to the user.

### Command: `git-manager list`

Inputs:
- `branches.yaml`, `$DEV_BRANCH`.

Outputs:
- `git log --graph` of the listed branches beyond `origin/main`, then per branch: topic,
  description, PR, worktree, commits behind main, push state, and whether the dev branch has it.

Args:
- Extra args are passed to `git log`.

### Command: `git-manager build-dev`

Inputs:
- `branches.yaml`, `$DEV_BRANCH`, `$EXPERIMENT_PATHS`.

Outputs:
- `$DEV_BRANCH` rebuilt as `origin/main` with every listed branch merged in `branches.yaml` order,
  except those marked `skip_dev: true`.

Comments:
- On a conflict it prints a `FLAG:` with the files and leaves the dev branch unchanged. Fix it by
  rebasing the branch onto `origin/main` (ask first).
