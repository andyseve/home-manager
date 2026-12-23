"""Print the worktree path for the dev branch or one of its task or config branches."""

import argparse
import sys

from git_manager.core import branch_worktree, fetch_env_var


def switch(args: argparse.Namespace) -> int:
    dev_branch = fetch_env_var("DEV_BRANCH")
    branch = dev_branch if args.target is None else f"{dev_branch}_{args.target}"
    worktree = branch_worktree(branch) or sys.exit(f"no worktree has {branch} checked out")
    print(worktree)
    return 0
