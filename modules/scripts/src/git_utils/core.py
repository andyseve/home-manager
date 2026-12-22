"""Data structures and command helpers shared by the git-manager commands."""

import os

# subprocess is only called with argv lists, never a shell string.
import subprocess  # nosec B404
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NamedTuple, TypeAlias, overload

import yaml

GitRef: TypeAlias = str  # anything git resolves: a branch, ref, sha, or `<rev>^`
GitCommit: TypeAlias = str  # a full commit sha
GitTree: TypeAlias = str  # a tree sha
BranchName: TypeAlias = str  # without refs/heads/

BASE: GitRef = "origin/main"
BRANCH_FIELDS = ("description", "pull_request", "skip_dev")
CommandError: TypeAlias = subprocess.CalledProcessError


@dataclass
class Branch:
    name: BranchName
    topic: str
    description: str | None
    pull_request: int | None
    skip_dev: bool


@dataclass
class Worktree:
    path: Path
    branch: BranchName | None
    head: GitCommit


class CommandResult(NamedTuple):
    stdout: str  # empty without capture_output
    returncode: int


def run_git_command(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin: str | None = None,
    check: bool = True,
    capture_output: bool = True,
) -> CommandResult:
    result = subprocess.run(  # nosec B603
        ("git", *args),
        cwd=cwd,
        env=env,
        input=stdin,
        check=check,
        capture_output=capture_output,
        text=True,
    )
    return CommandResult(result.stdout or "", result.returncode)


@overload
def fetch_env_var(name: str, *, raise_error: Literal[True] = True) -> str: ...


@overload
def fetch_env_var(name: str, *, raise_error: Literal[False]) -> str | None: ...


def fetch_env_var(name: str, *, raise_error: bool = True) -> str | None:
    value = os.environ.get(name)
    if value:
        return value
    if raise_error:
        sys.exit(f"{name} is not set")
    print(f"warning: {name} is not set", file=sys.stderr)
    return None


def display_path(path: Path) -> str:
    home = Path.home()
    return f"~/{path.relative_to(home)}" if path.is_relative_to(home) else str(path)


def exists(ref: GitRef) -> bool:
    return (
        run_git_command("rev-parse", "--verify", "--quiet", ref, check=False).returncode
        == 0
    )


def is_ancestor(ancestor: GitRef, descendant: GitRef) -> bool:
    return (
        run_git_command(
            "merge-base", "--is-ancestor", ancestor, descendant, check=False
        ).returncode
        == 0
    )


def count(revisions: list[str]) -> int:
    return int(run_git_command("rev-list", "--count", *revisions).stdout)


def push_status(branch: BranchName) -> str:
    remote = f"refs/remotes/origin/{branch}"
    if not exists(remote):
        return "not pushed"
    unpushed = count([branch, "--not", remote])
    return f"{unpushed} unpushed" if unpushed else ""


def list_worktrees() -> list[Worktree]:
    worktrees = []
    for block in (
        run_git_command("worktree", "list", "--porcelain").stdout.strip().split("\n\n")
    ):
        fields = dict(line.split(" ", 1) for line in block.splitlines() if " " in line)
        branch = fields.get("branch", "").removeprefix("refs/heads/") or None
        worktrees.append(
            Worktree(Path(fields["worktree"]), branch, fields.get("HEAD", ""))
        )
    return worktrees


def branch_worktree(branch: BranchName) -> Path | None:
    return next((w.path for w in list_worktrees() if w.branch == branch), None)


def require_clean(worktree: Path, action: str) -> None:
    status = run_git_command(
        "status", "--porcelain", "--untracked-files=no", cwd=worktree
    ).stdout
    if status.strip():
        sys.exit(f"{display_path(worktree)} has uncommitted changes; {action}")


def move_branch(branch: BranchName, target: GitCommit) -> Path | None:
    worktree = branch_worktree(branch)
    if worktree:
        require_clean(worktree, f"{branch} not moved to {target[:11]}")
        run_git_command("reset", "--quiet", "--keep", target, cwd=worktree)
    else:
        run_git_command("branch", "--force", branch, target)
    return worktree


def listed_branches(reports: str) -> list[Branch]:
    yaml_path = Path(reports) / "pull_requests" / "branches.yaml"
    if not yaml_path.exists():
        sys.exit(f"missing {yaml_path}; see `git-manager sync --help` for its format")
    topics = (yaml.safe_load(yaml_path.read_text()) or {}).get("topics") or []
    branches = []
    for topic in topics:
        for name, fields in (topic.get("branches") or {}).items():
            if not isinstance(fields, dict) or not fields.keys() <= set(BRANCH_FIELDS):
                sys.exit(
                    f"{yaml_path}: {name}: expected a dict with keys {', '.join(BRANCH_FIELDS)}"
                )
            branches.append(
                Branch(
                    name,
                    topic["name"],
                    fields.get("description"),
                    fields.get("pull_request"),
                    bool(fields.get("skip_dev")),
                )
            )
    return branches
