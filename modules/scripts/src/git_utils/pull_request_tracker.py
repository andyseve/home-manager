#!/usr/bin/env python3
"""Render a project's pull request summary from a hand-edited branches.yaml.

Reads $REPORTS/pull_requests/branches.yaml:

    topics:
      - name: Some topic
        branches:
          <branch>: <pr number>   # leave empty when there is no PR yet

Writes pull_requests.md and one <branch>.md per listed branch in the same
directory. Only PR numbers listed in the yaml are fetched from GitHub.
"""

import argparse
import concurrent.futures
import enum
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

DESC_START = "<!-- pr-description:start -->"
DESC_END = "<!-- pr-description:end -->"


class PrState(enum.Enum):
    MERGED = "\uf419"
    OPEN = "\uf407"
    DRAFT = "\uf4dd"
    CLOSED = "\uf4dc"


@dataclass
class Worktree:
    path: Path
    branch: str | None


@dataclass
class PullRequest:
    number: int
    branch: str
    title: str
    body: str
    state: PrState
    url: str


def run(*cmd, cwd=None):
    return subprocess.run(
        cmd, cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def list_worktrees():
    worktrees = []
    for block in run("git", "worktree", "list", "--porcelain").strip().split("\n\n"):
        fields = dict(line.split(" ", 1) for line in block.splitlines() if " " in line)
        branch = fields.get("branch", "").removeprefix("refs/heads/") or None
        worktrees.append(Worktree(Path(fields["worktree"]), branch))
    return worktrees


def belongs_to(branch, root_branch):
    return branch == root_branch or branch.startswith(root_branch + "_")


def project_worktrees(worktrees, current_branch):
    """Return (project root, its worktrees); a project root's branch is a `_`-prefix of its worktrees' branches."""
    roots = [
        w
        for w in worktrees
        if w.branch and current_branch and belongs_to(current_branch, w.branch)
    ]
    if not roots:
        return worktrees[0], worktrees
    root = min(roots, key=lambda w: len(w.branch))
    return root, [
        w for w in worktrees if w.branch and belongs_to(w.branch, root.branch)
    ]


def fetch_pull_request(number):
    fields = "number,headRefName,title,body,state,isDraft,url"
    data = json.loads(run("gh", "pr", "view", str(number), "--json", fields))
    state = (
        PrState.DRAFT
        if data["isDraft"] and data["state"] == "OPEN"
        else PrState[data["state"]]
    )
    body = data["body"].replace("\r\n", "\n").strip()
    return PullRequest(
        data["number"], data["headRefName"], data["title"], body, state, data["url"]
    )


def display_path(path):
    home = Path.home()
    return f"~/{path.relative_to(home)}" if path.is_relative_to(home) else str(path)


def notes_name(branch):
    return branch.replace("/", "_") + ".md"


def description_block(pull_request):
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


def split_notes(text):
    """Return (description block, rest) of a <branch>.md, or (None, text) without markers."""
    start, end = text.find(DESC_START), text.find(DESC_END)
    if start != 0 or end < 0:
        return None, text
    end += len(DESC_END)
    return text[:end], text[end:]


def sync_notes(path, branch, pull_request, force):
    """Write the description block into a <branch>.md; return a flag message on mismatch."""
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


def render_summary(topics, pull_requests, branch_paths, extra_worktrees):
    lines = ["# Pull requests", ""]
    for topic in topics:
        lines += [f"## {topic['name']}", ""]
        for branch, number in topic["branches"].items():
            pull_request = pull_requests.get(number)
            if pull_request:
                lines.append(
                    f"- {pull_request.state.value} [#{pull_request.number}]({pull_request.url}) {pull_request.title}"
                )
        lines.append("")

    lines += [
        "## Worktrees",
        "",
        "| Branch | PR | Worktree | Notes |",
        "| --- | --- | --- | --- |",
    ]
    rows = [(b, n, True) for topic in topics for b, n in topic["branches"].items()]
    rows += [(w.branch, None, False) for w in extra_worktrees]
    for branch, number, has_notes in rows:
        pull_request = pull_requests.get(number)
        pull_request_cell = (
            f"[#{pull_request.number}]({pull_request.url})"
            if pull_request
            else (f"#{number}" if number else "")
        )
        path = branch_paths.get(branch)
        path_cell = f"`{display_path(path)}`" if path else ""
        notes_cell = f"[notes]({notes_name(branch)})" if has_notes else ""
        lines.append(
            f"| `{branch}` | {pull_request_cell} | {path_cell} | {notes_cell} |"
        )
    return "\n".join(lines) + "\n"


def listed_branches(topics):
    return {b for topic in topics for b in topic["branches"]}


def check_yaml(topics):
    flags = []
    seen_branches, seen_numbers = {}, {}
    for topic in topics:
        for branch, number in topic["branches"].items():
            if branch in seen_branches:
                flags.append(
                    f"{branch}: listed under both '{seen_branches[branch]}' and '{topic['name']}'"
                )
            seen_branches[branch] = topic["name"]
            if number is None:
                continue
            if not isinstance(number, int):
                flags.append(f"{branch}: PR number {number!r} is not an integer")
                topic["branches"][branch] = None
                continue
            if number in seen_numbers:
                flags.append(
                    f"{branch}: #{number} is also listed for {seen_numbers[number]}"
                )
            seen_numbers[number] = branch
    return flags


def fetch_pull_requests(numbers):
    pull_requests, flags = {}, []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_pull_request, n): n for n in numbers}
        for future, number in futures.items():
            try:
                pull_requests[number] = future.result()
            except subprocess.CalledProcessError as error:
                flags.append(f"#{number}: gh pr view failed: {error.stderr.strip()}")
    return pull_requests, flags


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--force-sync-desc",
        action="store_true",
        help="overwrite local description blocks that differ from GitHub",
    )
    args = parser.parse_args()

    reports = os.environ.get("REPORTS")
    if not reports:
        sys.exit("REPORTS is not set")

    worktrees = list_worktrees()
    current_branch = run("git", "branch", "--show-current").strip() or None
    _, worktrees = project_worktrees(worktrees, current_branch)
    out_dir = Path(reports) / "pull_requests"
    yaml_path = out_dir / "branches.yaml"
    if not yaml_path.exists():
        sys.exit(
            f"missing {yaml_path}; see `{Path(sys.argv[0]).name} --help` for its format"
        )

    topics = (yaml.safe_load(yaml_path.read_text()) or {}).get("topics") or []
    for topic in topics:
        topic["branches"] = topic.get("branches") or {}
    flags = check_yaml(topics)

    numbers = {n for t in topics for n in t["branches"].values() if isinstance(n, int)}
    pull_requests, fetch_flags = fetch_pull_requests(sorted(numbers))
    flags += fetch_flags

    for topic in topics:
        for branch, number in topic["branches"].items():
            pull_request = pull_requests.get(number)
            if pull_request and pull_request.branch != branch:
                flags.append(
                    f"{branch}: #{number} belongs to branch {pull_request.branch}"
                )
                pull_request = None
            flag = sync_notes(
                out_dir / notes_name(branch), branch, pull_request, args.force_sync_desc
            )
            if flag:
                flags.append(flag)

    branch_paths = {w.branch: w.path for w in worktrees}
    listed = listed_branches(topics)
    extra_worktrees = [w for w in worktrees if w.branch not in listed]
    (out_dir / "pull_requests.md").write_text(
        render_summary(topics, pull_requests, branch_paths, extra_worktrees)
    )

    print(f"wrote {display_path(out_dir / 'pull_requests.md')}")
    for flag in flags:
        print(f"FLAG: {flag}", file=sys.stderr)
    return 1 if flags else 0


if __name__ == "__main__":
    sys.exit(main())
