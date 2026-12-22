"""Data structures and git/shell helpers shared by the git-manager commands."""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

BASE = "origin/main"


@dataclass
class Branch:
    name: str
    topic: str
    pull_request: int | None
    skip_dev: bool


@dataclass
class Worktree:
    path: Path
    branch: str | None
    head: str


def run(*cmd, cwd=None):
    return subprocess.run(
        cmd, cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def env(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} is not set")
    return value


def display_path(path):
    home = Path.home()
    return f"~/{path.relative_to(home)}" if path.is_relative_to(home) else str(path)


def git_ok(*cmd, cwd=None):
    return subprocess.run(("git", *cmd), cwd=cwd, capture_output=True).returncode == 0


def exists(ref):
    return git_ok("rev-parse", "--verify", "--quiet", ref)


def is_ancestor(ancestor, descendant):
    return git_ok("merge-base", "--is-ancestor", ancestor, descendant)


def count(revisions):
    return int(run("git", "rev-list", "--count", *revisions))


def push_status(branch):
    remote = f"refs/remotes/origin/{branch}"
    if not exists(remote):
        return "not pushed"
    unpushed = count([branch, "--not", remote])
    return f"{unpushed} unpushed" if unpushed else ""


def list_worktrees():
    worktrees = []
    for block in run("git", "worktree", "list", "--porcelain").strip().split("\n\n"):
        fields = dict(line.split(" ", 1) for line in block.splitlines() if " " in line)
        branch = fields.get("branch", "").removeprefix("refs/heads/") or None
        worktrees.append(
            Worktree(Path(fields["worktree"]), branch, fields.get("HEAD", ""))
        )
    return worktrees


def branch_worktree(branch):
    return next((w.path for w in list_worktrees() if w.branch == branch), None)


def require_clean(worktree, action):
    if run(
        "git", "status", "--porcelain", "--untracked-files=no", cwd=worktree
    ).strip():
        sys.exit(f"{display_path(worktree)} has uncommitted changes; {action}")


def move_branch(branch, target):
    """Point branch at target, through the worktree that has it checked out if there is one."""
    worktree = branch_worktree(branch)
    if worktree:
        require_clean(worktree, f"{branch} not moved to {target[:11]}")
        run("git", "reset", "--quiet", "--keep", target, cwd=worktree)
    else:
        run("git", "branch", "--force", branch, target)
    return worktree


def listed_branches(reports):
    yaml_path = Path(reports) / "pull_requests" / "branches.yaml"
    topics = (yaml.safe_load(yaml_path.read_text()) or {}).get("topics") or []
    branches = []
    for topic in topics:
        for name, entry in (topic.get("branches") or {}).items():
            fields = entry if isinstance(entry, dict) else {"pr": entry}
            branches.append(
                Branch(
                    name, topic["name"], fields.get("pr"), bool(fields.get("skip_dev"))
                )
            )
    return branches
