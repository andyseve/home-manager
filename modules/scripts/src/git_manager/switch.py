"""`git-manager switch`: print the worktree to cd into, detaching the dev worktree for experiments."""

import argparse
import sys
from pathlib import Path

from git_manager.core import (
    BASE,
    BranchName,
    branch_worktree,
    exists,
    fetch_env_var,
    is_ancestor,
    list_worktrees,
    require_clean,
    run_git_command,
)
from git_manager.dev import EXPERIMENTS
from git_manager.experiments import experiments_branch


def dev_worktree(dev_branch: BranchName) -> Path | None:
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


def switch(args: argparse.Namespace) -> int:
    dev_branch = fetch_env_var("DEV_BRANCH")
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
        run_git_command("switch", "--quiet", "--detach", experiments, cwd=worktree)
    elif args.target is None:
        worktree = dev_worktree(dev_branch) or sys.exit(
            f"no worktree has {dev_branch} checked out"
        )
        if branch_worktree(dev_branch) != worktree:
            require_clean(worktree, f"not switched to {dev_branch}")
            run_git_command("switch", "--quiet", dev_branch, cwd=worktree)
    else:
        branch = f"{dev_branch}_{args.target}"
        worktree = branch_worktree(branch) or sys.exit(
            f"no worktree has {branch} checked out"
        )
    print(worktree)
    return 0
