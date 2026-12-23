"""`git-manager build-dev`: build a fresh snapshot and record it on $DEV_BRANCH."""

import argparse
import sys

from git_manager.core import (
    BASE,
    Branch,
    BranchName,
    GitCommit,
    branch_worktree,
    display_path,
    exists,
    fetch_env_var,
    is_ancestor,
    listed_branches,
    merge_tree,
    require_clean,
    rev_parse,
    run_git_command,
)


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


def build_dev(_args: argparse.Namespace) -> int:
    dev_branch, reports = fetch_env_var("DEV_BRANCH"), fetch_env_var("REPORTS")
    run_git_command("fetch", "--quiet", "origin", BASE.removeprefix("origin/"))
    branches, skipped = split_active(listed_branches(reports), dev_branch)
    for message in skipped:
        print(f"skip {message}")

    dev_ref = f"refs/heads/{dev_branch}"
    starting_tip = rev_parse(dev_ref) if exists(dev_ref) else None
    base = rev_parse(BASE)
    previous = starting_tip or base
    snapshot = base
    tree = rev_parse(f"{base}^{{tree}}")
    inputs = [(BASE, base)] + [
        (branch.name, rev_parse(f"refs/heads/{branch.name}")) for branch in branches
    ]
    merged = []
    for name, source_tip in inputs[1:]:
        if is_ancestor(source_tip, snapshot):
            continue
        tree, conflicts = merge_tree(snapshot, source_tip)
        if conflicts:
            print(f"ERROR: {name}: merge conflicts in {dev_branch}:", file=sys.stderr)
            for path in conflicts:
                print(f"  {path}", file=sys.stderr)
            print(f"{dev_branch} left unchanged", file=sys.stderr)
            return 1
        # Temporary commits let each merge see the ancestry of earlier inputs.
        snapshot = run_git_command(
            "commit-tree", tree, "-p", snapshot, "-p", source_tip, "-m", f"Merge {name}"
        ).stdout.strip()
        merged.append(name)

    new_parents = {
        source_tip: None
        for _, source_tip in inputs
        if not is_ancestor(source_tip, previous)
    }
    tip = previous
    if new_parents or tree != rev_parse(f"{previous}^{{tree}}"):
        parents = ["-p", previous]
        for source_tip in new_parents:
            parents.extend(("-p", source_tip))
        message = "\n".join(
            [
                f"Integrate branches into {dev_branch}",
                "",
                f"Previous dev: {previous}" if starting_tip else f"Base: {previous}",
                "",
                "Inputs:",
                *(f"- {name} at {source_tip}" for name, source_tip in inputs),
            ]
        )
        tip = run_git_command(
            "commit-tree", tree, *parents, "-m", message
        ).stdout.strip()

    worktree = branch_worktree(dev_branch)
    if tip != starting_tip:
        if worktree:
            require_clean(worktree, f"{dev_branch} not updated")
            run_git_command("merge", "--quiet", "--ff-only", tip, cwd=worktree)
        else:
            run_git_command("update-ref", dev_ref, tip, starting_tip or "")
        for name in merged:
            print(f"merge {name}")
    where = f" in {display_path(worktree)}" if worktree else ""
    print(f"{dev_branch} -> {tip[:11]}{where}")
    return 0
