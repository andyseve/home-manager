"""`git-manager build-dev`: rebuild $DEV_BRANCH from origin/main and the listed branches."""

import subprocess
import sys

from git_utils.common import (
    BASE,
    display_path,
    env,
    exists,
    is_ancestor,
    listed_branches,
    move_branch,
    run,
)

EXPERIMENTS = "experiments"


def split_active(branches, dev_branch):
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


def direct_commits(dev_branch):
    """Commits made on the dev branch itself, newest first."""
    if not exists(f"refs/heads/{dev_branch}"):
        return []
    return run(
        "git", "rev-list", "--first-parent", "--no-merges", dev_branch, "--not", BASE
    ).split()


def merge_tree(ours, theirs):
    """Return (tree, conflicted paths) of merging theirs into ours, without touching any worktree."""
    result = subprocess.run(
        (
            "git",
            "merge-tree",
            "--write-tree",
            "--name-only",
            "--no-messages",
            ours,
            theirs,
        ),
        capture_output=True,
        text=True,
    )
    if result.returncode not in (0, 1):
        raise subprocess.CalledProcessError(
            result.returncode, result.args, result.stdout, result.stderr
        )
    tree, *paths = result.stdout.splitlines()
    return tree, [p for p in paths if p]


def build_dev(_args):
    dev_branch, reports = env("DEV_BRANCH"), env("REPORTS")
    run("git", "fetch", "--quiet", "origin", BASE.removeprefix("origin/"))
    branches, skipped = split_active(listed_branches(reports), dev_branch)
    for message in skipped:
        print(f"skip {message}")

    if direct := direct_commits(dev_branch):
        sys.exit(
            f"{dev_branch} has {len(direct)} commit(s) made on it directly; move configs with "
            f"`git-manager {EXPERIMENTS} add` and code to a working branch first"
        )

    tip = run("git", "rev-parse", BASE).strip()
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
        tip = run(
            "git", "commit-tree", tree, "-p", tip, "-p", branch.name, "-m", message
        ).strip()
        print(f"merge {branch.name}")

    worktree = move_branch(dev_branch, tip)
    where = f" in {display_path(worktree)}" if worktree else ""
    print(f"{dev_branch} -> {tip[:11]}{where}")
    return 0
