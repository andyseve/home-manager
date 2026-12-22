"""Data structures and command helpers shared by the git-manager commands."""

import concurrent.futures
import enum
import json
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


class PrState(enum.Enum):
    MERGED = "\uf419"
    OPEN = "\uf407"
    DRAFT = "\uf4dd"
    CLOSED = "\uf4dc"


@dataclass
class PullRequest:
    number: int
    branch: BranchName
    title: str
    body: str
    state: PrState
    url: str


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


def run_gh_query(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin: str | None = None,
    check: bool = True,
    capture_output: bool = True,
) -> CommandResult:
    result = subprocess.run(  # nosec B603
        ("gh", *args),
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


def belongs_to(branch: BranchName, root_branch: BranchName) -> bool:
    return branch == root_branch or branch.startswith(root_branch + "_")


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


def rev_parse(ref: GitRef) -> GitCommit:
    return run_git_command("rev-parse", ref).stdout.strip()


def log_line(ref: GitRef) -> str:
    return run_git_command("log", "-1", "--format=%h %s", ref).stdout.strip()


def changed_paths(old: GitRef, new: GitRef) -> list[str]:
    return run_git_command("diff", "--name-only", old, new).stdout.split()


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


def fetch_pull_request(number: int) -> PullRequest:
    fields = "number,headRefName,title,body,state,isDraft,url"
    result = run_gh_query("pr", "view", str(number), "--json", fields)
    data = json.loads(result.stdout)
    state = (
        PrState.DRAFT
        if data["isDraft"] and data["state"] == "OPEN"
        else PrState[data["state"]]
    )
    body = data["body"].replace("\r\n", "\n").strip()
    return PullRequest(
        data["number"], data["headRefName"], data["title"], body, state, data["url"]
    )


def fetch_pull_requests(
    numbers: list[int],
) -> tuple[dict[int | None, PullRequest], list[str]]:
    pull_requests: dict[int | None, PullRequest] = {}
    flags: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_pull_request, n): n for n in numbers}
        for future, number in futures.items():
            try:
                pull_requests[number] = future.result()
            except CommandError as error:
                flags.append(f"#{number}: gh pr view failed: {error.stderr.strip()}")
    return pull_requests, flags
