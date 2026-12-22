"""`git-manager list`: the branch tree beyond origin/main, then a status line per branch."""

import subprocess

from git_utils.common import (
    BASE,
    count,
    display_path,
    env,
    exists,
    is_ancestor,
    list_worktrees,
    listed_branches,
    push_status,
    run,
)
from git_utils.dev import direct_commits, split_active
from git_utils.experiments import experiments_line


def branch_status(branch, dev_branch, worktrees):
    parts = [
        f"#{branch.pull_request}" if branch.pull_request else "no PR",
        f"[{branch.topic}]",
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


def list_branches(args):
    dev_branch, reports = env("DEV_BRANCH"), env("REPORTS")
    active, skipped = split_active(listed_branches(reports), dev_branch)
    worktrees = {w.branch: w.path for w in list_worktrees() if w.branch}
    if active:
        graph = (
            "git",
            "log",
            "--graph",
            "--oneline",
            "--decorate",
            "--boundary",
            *args.git_log_args,
        )
        subprocess.run((*graph, *(b.name for b in active), "--not", BASE), check=True)
        print()
    for branch in active:
        print(f"{branch.name}  {branch_status(branch, dev_branch, worktrees)}")
    if not exists(f"refs/heads/{dev_branch}"):
        print(f"{dev_branch} does not exist yet")
    for sha in direct_commits(dev_branch):
        print(
            f"! {run('git', 'log', '-1', '--format=%h %s', sha).strip()} (made on {dev_branch} directly)"
        )
    print(experiments_line(dev_branch))
    for message in skipped:
        print(f"skip {message}")
    return 0
