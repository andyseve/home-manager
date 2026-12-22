"""`git-manager sync`: render a project's pull request summary from a hand-edited branches.yaml.

Reads $REPORTS/pull_requests/branches.yaml:

    topics:
      - name: Some topic
        branches:
          <branch>:
            description: <text>
            pull_request: <pr number>   # leave out until the PR exists
            skip_dev: true              # keep out of $DEV_BRANCH; defaults to false

Writes pull_requests.md and one <branch>.md per listed branch in the same
directory. Only PR numbers listed in the yaml are fetched from GitHub.
"""

import argparse
import concurrent.futures
import enum
import json
import subprocess  # nosec B404
import sys
from dataclasses import dataclass
from pathlib import Path

from git_utils.core import (
    Branch,
    BranchName,
    CommandError,
    Worktree,
    display_path,
    fetch_env_var,
    list_worktrees,
    listed_branches,
    run_git_command,
)

DESC_START = "<!-- pr-description:start -->"
DESC_END = "<!-- pr-description:end -->"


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


def belongs_to(branch: BranchName, root_branch: BranchName) -> bool:
    return branch == root_branch or branch.startswith(root_branch + "_")


def project_worktrees(
    worktrees: list[Worktree], current_branch: BranchName | None
) -> tuple[Worktree, list[Worktree]]:
    """Return (project root, its worktrees); a project root's branch is a `_`-prefix of its worktrees' branches."""
    roots = [
        w
        for w in worktrees
        if w.branch and current_branch and belongs_to(current_branch, w.branch)
    ]
    if not roots:
        return worktrees[0], worktrees
    root = min(roots, key=lambda w: len(w.branch or ""))
    return root, [
        w for w in worktrees if w.branch and belongs_to(w.branch, root.branch or "")
    ]


def fetch_pull_request(number: int) -> PullRequest:
    fields = "number,headRefName,title,body,state,isDraft,url"
    result = subprocess.run(  # nosec B603
        ("gh", "pr", "view", str(number), "--json", fields),
        check=True,
        capture_output=True,
        text=True,
    )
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


def notes_name(branch: BranchName) -> str:
    return branch.replace("/", "-") + ".md"


def description_block(pull_request: PullRequest | None) -> str:
    lines = [
        DESC_START,
        (
            f"# [#{pull_request.number}]({pull_request.url}) {pull_request.title}"
            if pull_request
            else ""
        ),
        "",
    ]
    if pull_request and pull_request.body:
        lines += [pull_request.body, ""]
    return "\n".join(lines + [DESC_END])


def split_notes(text: str) -> tuple[str | None, str]:
    start, end = text.find(DESC_START), text.find(DESC_END)
    if start != 0 or end < 0:
        return None, text
    end += len(DESC_END)
    return text[:end], text[end:]


def sync_notes(
    path: Path, branch: BranchName, pull_request: PullRequest | None, force: bool
) -> str | None:
    block = description_block(pull_request)
    if not path.exists():
        path.write_text(f"{block}\n\n## Notes\n")
        return None
    if pull_request is None:
        return None
    local_block, rest = split_notes(path.read_text())
    if local_block is None:
        path.write_text(f"{block}\n\n{rest}")
        return None
    if local_block == block:
        return None
    if force or local_block == description_block(None):
        path.write_text(block + rest)
        return None
    return f"{branch}: description in {path.name} differs from GitHub (rerun with --force-sync-desc to overwrite)"


def group_by_topic(branches: list[Branch]) -> dict[str, list[Branch]]:
    topics: dict[str, list[Branch]] = {}
    for branch in branches:
        topics.setdefault(branch.topic, []).append(branch)
    return topics


def render_summary(
    branches: list[Branch],
    pull_requests: dict[int | None, PullRequest],
    branch_paths: dict[BranchName | None, Path],
    extra_worktrees: list[Worktree],
) -> str:
    lines = ["# Pull requests", ""]
    for topic, topic_branches in group_by_topic(branches).items():
        lines += [f"## {topic}", ""]
        for branch in topic_branches:
            pull_request = pull_requests.get(branch.pull_request)
            if pull_request:
                lines.append(
                    f"- {pull_request.state.value} [#{pull_request.number}]({pull_request.url}) {pull_request.title}"
                )
        lines.append("")

    lines += [
        "## Worktrees",
        "",
        "| Branch | Description | PR | Worktree | Notes |",
        "| --- | --- | --- | --- | --- |",
    ]
    rows: list[tuple[BranchName | None, str | None, int | None, bool]] = [
        (b.name, b.description, b.pull_request, True) for b in branches
    ]
    rows += [(w.branch, None, None, False) for w in extra_worktrees]
    for name, description, number, has_notes in rows:
        pull_request = pull_requests.get(number)
        pull_request_cell = (
            f"[#{pull_request.number}]({pull_request.url})"
            if pull_request
            else (f"#{number}" if number else "")
        )
        path = branch_paths.get(name)
        path_cell = f"`{display_path(path)}`" if path else ""
        notes_cell = f"[notes]({notes_name(name)})" if has_notes and name else ""
        lines.append(
            f"| `{name}` | {description or ''} | {pull_request_cell} | {path_cell} | {notes_cell} |"
        )
    return "\n".join(lines) + "\n"


def check_branches(branches: list[Branch]) -> list[str]:
    """Flag duplicate branches and PR numbers; clears PR numbers that are not integers."""
    flags = []
    seen_topics: dict[BranchName, str] = {}
    seen_numbers: dict[int, BranchName] = {}
    for branch in branches:
        if branch.name in seen_topics:
            flags.append(
                f"{branch.name}: listed under both '{seen_topics[branch.name]}' and '{branch.topic}'"
            )
        seen_topics[branch.name] = branch.topic
        number = branch.pull_request
        if number is None:
            continue
        if not isinstance(number, int):
            flags.append(f"{branch.name}: PR number {number!r} is not an integer")
            branch.pull_request = None
            continue
        if number in seen_numbers:
            flags.append(
                f"{branch.name}: #{number} is also listed for {seen_numbers[number]}"
            )
        seen_numbers[number] = branch.name
    return flags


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


def sync(args: argparse.Namespace) -> int:
    reports = fetch_env_var("REPORTS")
    current_branch = run_git_command("branch", "--show-current").stdout.strip() or None
    _, worktrees = project_worktrees(list_worktrees(), current_branch)
    out_dir = Path(reports) / "pull_requests"

    branches = listed_branches(reports)
    flags = check_branches(branches)

    numbers = {b.pull_request for b in branches if b.pull_request is not None}
    pull_requests, fetch_flags = fetch_pull_requests(sorted(numbers))
    flags += fetch_flags

    for branch in branches:
        pull_request = pull_requests.get(branch.pull_request)
        if pull_request and pull_request.branch != branch.name:
            flags.append(
                f"{branch.name}: #{branch.pull_request} belongs to branch {pull_request.branch}"
            )
            pull_request = None
        flag = sync_notes(
            out_dir / notes_name(branch.name),
            branch.name,
            pull_request,
            args.force_sync_desc,
        )
        if flag:
            flags.append(flag)

    branch_paths: dict[BranchName | None, Path] = {w.branch: w.path for w in worktrees}
    listed = {b.name for b in branches}
    extra_worktrees = [w for w in worktrees if w.branch not in listed]
    (out_dir / "pull_requests.md").write_text(
        render_summary(branches, pull_requests, branch_paths, extra_worktrees)
    )

    print(f"wrote {display_path(out_dir / 'pull_requests.md')}")
    for flag in flags:
        print(f"FLAG: {flag}", file=sys.stderr)
    return 1 if flags else 0
