"""`git-manager experiments`: the append-only $DEV_BRANCH-experiments branch of experiment configs."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

from git_utils.core import (
    BASE,
    BranchName,
    GitCommit,
    GitRef,
    GitTree,
    branch_worktree,
    count,
    display_path,
    exists,
    fetch_env_var,
    is_ancestor,
    move_branch,
    push_status,
    require_clean,
    run_git_command,
)
from git_utils.dev import EXPERIMENTS, direct_commits


def experiments_branch(dev_branch: BranchName) -> BranchName:
    return f"{dev_branch}-{EXPERIMENTS}"


def experiments_line(dev_branch: BranchName) -> str:
    experiments = experiments_branch(dev_branch)
    if not exists(f"refs/heads/{experiments}"):
        return f"{experiments}  (does not exist yet)"
    tip = run_git_command("log", "-1", "--format=%h %s", experiments).stdout.strip()
    runs = count(["--first-parent", experiments, "--not", BASE])
    return "  ".join(
        p
        for p in (experiments, tip, f"{runs} config commits", push_status(experiments))
        if p
    )


def changed_paths(old: GitRef, new: GitRef) -> list[str]:
    return run_git_command("diff", "--name-only", old, new).stdout.split()


def under(path: str, prefixes: list[str]) -> bool:
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in prefixes)


def overlay_tree(
    dev_tip: GitCommit, experiments_tip: GitCommit | None, paths: list[str]
) -> GitTree:
    """Tree of dev_tip plus the files under paths that only experiments_tip has."""
    with tempfile.TemporaryDirectory() as tmp:
        index_env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def git(*args: str, stdin: str | None = None) -> str:
            return run_git_command(*args, env=index_env, stdin=stdin).stdout

        git("read-tree", dev_tip)
        if experiments_tip:
            on_dev = set(git("ls-files", "--", *paths).splitlines())
            entries = git(
                "ls-tree", "-r", "--full-tree", experiments_tip, "--", *paths
            ).splitlines()
            missing = [e for e in entries if e.split("\t", 1)[1] not in on_dev]
            if missing:
                git("update-index", "--index-info", stdin="\n".join(missing) + "\n")
        return git("write-tree").strip()


def experiments_add(dev_branch: BranchName) -> int:
    paths = [p for p in fetch_env_var("EXPERIMENT_PATHS").split(":") if p]
    experiments = experiments_branch(dev_branch)
    remote = f"refs/remotes/origin/{experiments}"
    if worktree := branch_worktree(experiments):
        sys.exit(
            f"{experiments} is checked out in {display_path(worktree)}; it must have no worktree"
        )

    direct = direct_commits(dev_branch)
    if not direct:
        sys.exit(
            f"{dev_branch} has no commits made on it directly; commit the configs there first"
        )
    if (
        run_git_command(
            "rev-list",
            "--first-parent",
            f"--max-count={len(direct)}",
            dev_branch,
        ).stdout.split()
        != direct
    ):
        sys.exit(
            f"{dev_branch} has direct commits below its merges; rebuild it after moving them"
        )
    built_tip = run_git_command("rev-parse", f"{direct[-1]}^").stdout.strip()
    outside = [p for p in changed_paths(built_tip, dev_branch) if not under(p, paths)]
    if outside:
        sys.exit(
            "config commits touch files outside $EXPERIMENT_PATHS:\n"
            + "\n".join(f"  {p}" for p in outside)
        )

    old_tip = (
        run_git_command("rev-parse", experiments).stdout.strip()
        if exists(f"refs/heads/{experiments}")
        else None
    )
    if exists(remote) and not (old_tip and is_ancestor(remote, old_tip)):
        sys.exit(
            f"local {experiments} does not contain origin/{experiments}; fetch and fast-forward it first"
        )

    dev_tip = run_git_command("rev-parse", dev_branch).stdout.strip()
    tree = overlay_tree(dev_tip, old_tip, paths)
    subjects = run_git_command(
        "log", "--reverse", "--format=%s", f"{built_tip}..{dev_tip}"
    ).stdout.strip()
    first_parent = old_tip or run_git_command("rev-parse", BASE).stdout.strip()
    parents = ["-p", first_parent, "-p", dev_tip]
    new_tip = run_git_command(
        "commit-tree", tree, *parents, "-m", f"Experiment configs\n\n{subjects}"
    ).stdout.strip()

    worktree = branch_worktree(dev_branch)
    if worktree:
        require_clean(worktree, f"{experiments} not updated")
    run_git_command(
        "update-ref", f"refs/heads/{experiments}", new_tip, old_tip or "0" * 40
    )
    move_branch(dev_branch, built_tip)
    print(f"{experiments} -> {new_tip[:11]}; {dev_branch} -> {built_tip[:11]}")
    print(
        f"next: git-manager switch {EXPERIMENTS}, launch, then: git push origin {experiments}"
    )
    return 0


def experiments(args: argparse.Namespace) -> int:
    dev_branch = fetch_env_var("DEV_BRANCH")
    if args.action == "add":
        return experiments_add(dev_branch)
    print(experiments_line(dev_branch))
    return 0
