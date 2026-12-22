"""`git-manager list`: the branch tree beyond origin/main, then a status line per branch."""

import argparse
from pathlib import Path

from git_utils.core import (
    BASE,
    Branch,
    BranchName,
    count,
    display_path,
    exists,
    fetch_env_var,
    is_ancestor,
    list_worktrees,
    listed_branches,
    push_status,
    run_git_command,
)
from git_utils.dev import direct_commits, split_active
from git_utils.experiments import experiments_line


def branch_status(
    branch: Branch, dev_branch: BranchName, worktrees: dict[BranchName, Path]
) -> str:
    parts = [
        f"#{branch.pull_request}" if branch.pull_request else "no PR",
        f"[{branch.topic}]",
        branch.description or "",
    ]
    if branch.name in worktrees:
        parts.append(display_path(worktrees[branch.name]))
    behind = count([f"{branch.name}..{BASE}"])
    if behind:
        parts.append(f"{behind} behind main")
    parts.append(push_status(branch.name))
    if not is_ancestor(branch.name, dev_branch):
        parts.append(f"NOT IN {dev_branch}")
    return "  ".join(p for p in parts if p)


def list_branches(args: argparse.Namespace) -> int:
    dev_branch, reports = fetch_env_var("DEV_BRANCH"), fetch_env_var("REPORTS")
    active, skipped = split_active(listed_branches(reports), dev_branch)
    worktrees = {w.branch: w.path for w in list_worktrees() if w.branch}
    if active:
        graph = (
            "log",
            "--graph",
            "--oneline",
            "--decorate",
            "--boundary",
            *args.git_log_args,
        )
        run_git_command(
            *graph, *(b.name for b in active), "--not", BASE, capture_output=False
        )
        print()
    for branch in active:
        print(f"{branch.name}  {branch_status(branch, dev_branch, worktrees)}")
    if not exists(f"refs/heads/{dev_branch}"):
        print(f"{dev_branch} does not exist yet")
    for sha in direct_commits(dev_branch):
        print(
            f"! {run_git_command('log', '-1', '--format=%h %s', sha).stdout.strip()} (made on {dev_branch} directly)"
        )
    print(experiments_line(dev_branch))
    for message in skipped:
        print(f"skip {message}")
    return 0
