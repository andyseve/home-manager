"""`git-manager build-dev`: rebuild $DEV_BRANCH from origin/main and the listed branches."""

import argparse
import sys

from git_utils.core import (
    BASE,
    Branch,
    BranchName,
    GitCommit,
    GitRef,
    GitTree,
    display_path,
    exists,
    fetch_env_var,
    is_ancestor,
    listed_branches,
    move_branch,
    run_git_command,
)

EXPERIMENTS = "experiments"


def split_active(
    branches: list[Branch], dev_branch: BranchName
) -> tuple[list[Branch], list[str]]:
    """Return (branches with commits beyond BASE, skip messages)."""
    active, skipped = [], []
    for branch in branches:
        if branch.skip_dev:
            skipped.append(f"{branch.name}: skip_dev")
        elif not branch.name.startswith(dev_branch + "_"):
            skipped.append(f"{branch.name}: not a {dev_branch}_<task> branch")
        elif not exists(f"refs/heads/{branch.name}"):
            skipped.append(f"{branch.name}: no local branch")
        elif is_ancestor(branch.name, BASE):
            skipped.append(f"{branch.name}: already on {BASE}")
        else:
            active.append(branch)
    return active, skipped


def direct_commits(dev_branch: BranchName) -> list[GitCommit]:
    if not exists(f"refs/heads/{dev_branch}"):
        return []
    return run_git_command(
        "rev-list", "--first-parent", "--no-merges", dev_branch, "--not", BASE
    ).stdout.split()


def merge_tree(ours: GitRef, theirs: GitRef) -> tuple[GitTree, list[str]]:
    """Return (tree, conflicted paths) of merging theirs into ours, without touching any worktree."""
    stdout, returncode = run_git_command(
        "merge-tree",
        "--write-tree",
        "--name-only",
        "--no-messages",
        ours,
        theirs,
        check=False,
    )
    if returncode not in (0, 1):
        sys.exit(f"git merge-tree {ours} {theirs} failed with exit code {returncode}")
    tree, *paths = stdout.splitlines()
    return tree, [p for p in paths if p]


def build_dev(_args: argparse.Namespace) -> int:
    dev_branch, reports = fetch_env_var("DEV_BRANCH"), fetch_env_var("REPORTS")
    run_git_command("fetch", "--quiet", "origin", BASE.removeprefix("origin/"))
    branches, skipped = split_active(listed_branches(reports), dev_branch)
    for message in skipped:
        print(f"skip {message}")

    if direct := direct_commits(dev_branch):
        sys.exit(
            f"{dev_branch} has {len(direct)} commit(s) made on it directly; move configs with "
            f"`git-manager {EXPERIMENTS} add` and code to a working branch first"
        )

    tip = run_git_command("rev-parse", BASE).stdout.strip()
    for branch in branches:
        if is_ancestor(branch.name, tip):
            print(f"in   {branch.name} (merged with an earlier branch)")
            continue
        tree, conflicts = merge_tree(tip, branch.name)
        if conflicts:
            _, main_conflicts = merge_tree(BASE, branch.name)
            cause = (
                f"rebase it onto {BASE}"
                if main_conflicts
                else "it conflicts with branches merged before it"
            )
            print(f"FLAG: {branch.name}: merge conflicts ({cause}):", file=sys.stderr)
            for path in conflicts:
                print(f"  {path}", file=sys.stderr)
            print(f"{dev_branch} left unchanged", file=sys.stderr)
            return 1
        message = f"Merge branch '{branch.name}' into {dev_branch}"
        tip = run_git_command(
            "commit-tree", tree, "-p", tip, "-p", branch.name, "-m", message
        ).stdout.strip()
        print(f"merge {branch.name}")

    worktree = move_branch(dev_branch, tip)
    where = f" in {display_path(worktree)}" if worktree else ""
    print(f"{dev_branch} -> {tip[:11]}{where}")
    return 0
