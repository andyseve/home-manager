"""Build or show $DEV_BRANCH: origin/main with every branch in $REPORTS/pull_requests/branches.yaml merged in.

$DEV_BRANCH is `<user>-<project>` or `<user>/<project>`; its working branches are `$DEV_BRANCH_<task>`.
Listed branches that are missing locally or have nothing beyond origin/main are skipped.
"""

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

from git_utils.pull_request_tracker import display_path, list_worktrees, run

BASE = "origin/main"


@dataclass
class Branch:
    name: str
    topic: str
    pull_request: int | None


def env(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} is not set")
    return value


def git_ok(*cmd, cwd=None):
    return subprocess.run(("git", *cmd), cwd=cwd, capture_output=True).returncode == 0


def is_ancestor(ancestor, descendant):
    return git_ok("merge-base", "--is-ancestor", ancestor, descendant)


def count(revisions):
    return int(run("git", "rev-list", "--count", *revisions))


def listed_branches(reports):
    yaml_path = Path(reports) / "pull_requests" / "branches.yaml"
    topics = (yaml.safe_load(yaml_path.read_text()) or {}).get("topics") or []
    return [Branch(b, t["name"], n) for t in topics for b, n in (t.get("branches") or {}).items()]


def split_active(branches, dev_branch):
    """Return (branches with commits beyond BASE, skip messages)."""
    active, skipped = [], []
    for branch in branches:
        if not branch.name.startswith(dev_branch + "_"):
            skipped.append(f"{branch.name}: not a {dev_branch}_<task> branch")
        elif not git_ok("rev-parse", "--verify", "--quiet", f"refs/heads/{branch.name}"):
            skipped.append(f"{branch.name}: no local branch")
        elif is_ancestor(branch.name, BASE):
            skipped.append(f"{branch.name}: already on {BASE}")
        else:
            active.append(branch)
    return active, skipped


def merge_tree(ours, theirs):
    """Return (tree, conflicted paths) of merging theirs into ours, without touching any worktree."""
    result = subprocess.run(
        ("git", "merge-tree", "--write-tree", "--name-only", "--no-messages", ours, theirs),
        capture_output=True,
        text=True,
    )
    if result.returncode not in (0, 1):
        raise subprocess.CalledProcessError(result.returncode, result.args, result.stdout, result.stderr)
    tree, *paths = result.stdout.splitlines()
    return tree, [p for p in paths if p]


def dev_worktree(dev_branch):
    return next((w.path for w in list_worktrees() if w.branch == dev_branch), None)


def build():
    dev_branch, reports = env("DEV_BRANCH"), env("REPORTS")
    run("git", "fetch", "--quiet", "origin", BASE.removeprefix("origin/"))
    branches, skipped = split_active(listed_branches(reports), dev_branch)
    for message in skipped:
        print(f"skip {message}")

    exists = git_ok("rev-parse", "--verify", "--quiet", f"refs/heads/{dev_branch}")
    if exists:
        direct = run("git", "rev-list", "--first-parent", "--no-merges", dev_branch, "--not", BASE).split()
        if direct:
            sys.exit(f"{dev_branch} has {len(direct)} commit(s) made on it directly; move them to a working branch first")

    tip = run("git", "rev-parse", BASE).strip()
    for branch in branches:
        if is_ancestor(branch.name, tip):
            print(f"in   {branch.name} (merged with an earlier branch)")
            continue
        tree, conflicts = merge_tree(tip, branch.name)
        if conflicts:
            _, main_conflicts = merge_tree(BASE, branch.name)
            cause = f"rebase it onto {BASE}" if main_conflicts else "it conflicts with branches merged before it"
            print(f"FLAG: {branch.name}: merge conflicts ({cause}):", file=sys.stderr)
            for path in conflicts:
                print(f"  {path}", file=sys.stderr)
            print(f"{dev_branch} left unchanged", file=sys.stderr)
            return 1
        message = f"Merge branch '{branch.name}' into {dev_branch}"
        tip = run("git", "commit-tree", tree, "-p", tip, "-p", branch.name, "-m", message).strip()
        print(f"merge {branch.name}")

    worktree = dev_worktree(dev_branch)
    if worktree:
        if run("git", "status", "--porcelain", "--untracked-files=no", cwd=worktree).strip():
            sys.exit(f"{display_path(worktree)} has uncommitted changes; {dev_branch} not updated (built {tip[:11]})")
        run("git", "reset", "--quiet", "--keep", tip, cwd=worktree)
    else:
        run("git", "branch", "--force", dev_branch, tip)
    where = f" in {display_path(worktree)}" if worktree else ""
    print(f"{dev_branch} -> {tip[:11]}{where}")
    return 0


def parent_branch(branch, active):
    """The listed branch with the most commits that branch is stacked on, if any."""
    stacked_on = [b for b in active if b.name != branch.name and is_ancestor(b.name, branch.name)]
    return max(stacked_on, key=lambda b: count([b.name, "--not", BASE]), default=None)


def branch_status(branch, dev_branch, worktrees):
    parts = [f"#{branch.pull_request}" if branch.pull_request else "no PR", f"[{branch.topic}]"]
    if branch.name in worktrees:
        parts.append(display_path(worktrees[branch.name]))
    behind = count([f"{branch.name}..{BASE}"])
    if behind:
        parts.append(f"{behind} behind main")
    remote = f"refs/remotes/origin/{branch.name}"
    if not git_ok("rev-parse", "--verify", "--quiet", remote):
        parts.append("not pushed")
    elif unpushed := count([branch.name, "--not", remote]):
        parts.append(f"{unpushed} unpushed")
    if not is_ancestor(branch.name, dev_branch):
        parts.append(f"NOT IN {dev_branch}")
    return "  ".join(parts)


def tree():
    dev_branch, reports = env("DEV_BRANCH"), env("REPORTS")
    active, skipped = split_active(listed_branches(reports), dev_branch)
    worktrees = {w.branch: w.path for w in list_worktrees() if w.branch}
    parents = {b.name: parent_branch(b, active) for b in active}
    children = {}
    for branch in active:
        parent = parents[branch.name]
        children.setdefault(parent.name if parent else None, []).append(branch)

    if git_ok("rev-parse", "--verify", "--quiet", f"refs/heads/{dev_branch}"):
        behind = count([f"{dev_branch}..{BASE}"])
        print(f"{dev_branch}  {behind} behind main" + (f"  {display_path(worktrees[dev_branch])}" if dev_branch in worktrees else ""))
        for line in run("git", "log", "--first-parent", "--no-merges", "--format=%h %s", dev_branch, "--not", BASE).splitlines():
            print(f"    ! {line} (made on {dev_branch} directly)")
    else:
        print(f"{dev_branch}  (does not exist yet)")

    def render(branch, prefix, last):
        print(f"{prefix}{'└── ' if last else '├── '}{branch.name}  {branch_status(branch, dev_branch, worktrees)}")
        inner = prefix + ("    " if last else "│   ")
        kids = children.get(branch.name, [])
        exclude = [b.name for b in active if b.name != branch.name and is_ancestor(b.name, branch.name)]
        log = run("git", "log", "--no-merges", "--format=%h %s", branch.name, "--not", BASE, *exclude)
        for line in log.splitlines():
            print(f"{inner}{'│ ' if kids else '  '}  {line}")
        for i, kid in enumerate(kids):
            render(kid, inner, i == len(kids) - 1)

    roots = children.get(None, [])
    for i, root in enumerate(roots):
        render(root, "", i == len(roots) - 1)
    for message in skipped:
        print(f"skip {message}")
    return 0


def main_build():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    return build()


def main_tree():
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    return tree()
