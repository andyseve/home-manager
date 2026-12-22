"""`git-manager switch`: print the worktree to cd into, detaching the dev worktree for experiments."""

import sys

from git_utils.common import (
    BASE,
    branch_worktree,
    env,
    exists,
    is_ancestor,
    list_worktrees,
    require_clean,
    run,
)
from git_utils.dev import EXPERIMENTS
from git_utils.experiments import experiments_branch


def dev_worktree(dev_branch):
    """The worktree on the dev branch, or the one detached on the experiments branch."""
    path = branch_worktree(dev_branch)
    if path:
        return path
    experiments = experiments_branch(dev_branch)
    if not exists(f"refs/heads/{experiments}"):
        return None
    detached = [w for w in list_worktrees() if w.branch is None and w.head]
    return next(
        (
            w.path
            for w in detached
            if is_ancestor(w.head, experiments) and not is_ancestor(w.head, BASE)
        ),
        None,
    )


def switch(args):
    dev_branch = env("DEV_BRANCH")
    if args.target == EXPERIMENTS:
        experiments = experiments_branch(dev_branch)
        if not exists(f"refs/heads/{experiments}"):
            sys.exit(
                f"{experiments} does not exist yet; create it with `git-manager {EXPERIMENTS} add`"
            )
        worktree = dev_worktree(dev_branch) or sys.exit(
            f"no worktree has {dev_branch} checked out"
        )
        require_clean(worktree, f"not switched to {experiments}")
        run("git", "switch", "--quiet", "--detach", experiments, cwd=worktree)
    elif args.target is None:
        worktree = dev_worktree(dev_branch) or sys.exit(
            f"no worktree has {dev_branch} checked out"
        )
        if branch_worktree(dev_branch) != worktree:
            require_clean(worktree, f"not switched to {dev_branch}")
            run("git", "switch", "--quiet", dev_branch, cwd=worktree)
    else:
        branch = f"{dev_branch}_{args.target}"
        worktree = branch_worktree(branch) or sys.exit(
            f"no worktree has {branch} checked out"
        )
    print(worktree)
    return 0
