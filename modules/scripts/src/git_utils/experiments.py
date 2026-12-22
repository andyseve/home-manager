"""`git-manager experiments`: the append-only $DEV_BRANCH-experiments branch of experiment configs."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from git_utils.common import (
    BASE,
    branch_worktree,
    count,
    display_path,
    env,
    exists,
    is_ancestor,
    move_branch,
    push_status,
    require_clean,
    run,
)
from git_utils.dev import EXPERIMENTS, direct_commits


def experiments_branch(dev_branch):
    return f"{dev_branch}-{EXPERIMENTS}"


def experiments_line(dev_branch):
    experiments = experiments_branch(dev_branch)
    if not exists(f"refs/heads/{experiments}"):
        return f"{experiments}  (does not exist yet)"
    tip = run("git", "log", "-1", "--format=%h %s", experiments).strip()
    runs = count(["--first-parent", experiments, "--not", BASE])
    return "  ".join(
        p
        for p in (experiments, tip, f"{runs} config commits", push_status(experiments))
        if p
    )


def changed_paths(old, new):
    return run("git", "diff", "--name-only", old, new).split()


def under(path, prefixes):
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in prefixes)


def overlay_tree(dev_tip, experiments_tip, paths):
    """Tree of dev_tip plus the files under paths that only experiments_tip has."""
    with tempfile.TemporaryDirectory() as tmp:
        index_env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def git(*cmd, stdin=None):
            return subprocess.run(
                ("git", *cmd),
                env=index_env,
                input=stdin,
                check=True,
                capture_output=True,
                text=True,
            ).stdout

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


def experiments_add(dev_branch):
    paths = [p for p in env("EXPERIMENT_PATHS").split(":") if p]
    experiments = experiments_branch(dev_branch)
    remote = f"refs/remotes/origin/{experiments}"
    if branch_worktree(experiments):
        sys.exit(
            f"{experiments} is checked out in {display_path(branch_worktree(experiments))}; it must have no worktree"
        )

    direct = direct_commits(dev_branch)
    if not direct:
        sys.exit(
            f"{dev_branch} has no commits made on it directly; commit the configs there first"
        )
    if (
        run(
            "git",
            "rev-list",
            "--first-parent",
            f"--max-count={len(direct)}",
            dev_branch,
        ).split()
        != direct
    ):
        sys.exit(
            f"{dev_branch} has direct commits below its merges; rebuild it after moving them"
        )
    built_tip = run("git", "rev-parse", f"{direct[-1]}^").strip()
    outside = [p for p in changed_paths(built_tip, dev_branch) if not under(p, paths)]
    if outside:
        sys.exit(
            "config commits touch files outside $EXPERIMENT_PATHS:\n"
            + "\n".join(f"  {p}" for p in outside)
        )

    old_tip = (
        run("git", "rev-parse", experiments).strip()
        if exists(f"refs/heads/{experiments}")
        else None
    )
    if exists(remote) and not (old_tip and is_ancestor(remote, old_tip)):
        sys.exit(
            f"local {experiments} does not contain origin/{experiments}; fetch and fast-forward it first"
        )

    dev_tip = run("git", "rev-parse", dev_branch).strip()
    tree = overlay_tree(dev_tip, old_tip, paths)
    subjects = run(
        "git", "log", "--reverse", "--format=%s", f"{built_tip}..{dev_tip}"
    ).strip()
    first_parent = old_tip or run("git", "rev-parse", BASE).strip()
    parents = ["-p", first_parent, "-p", dev_tip]
    new_tip = run(
        "git", "commit-tree", tree, *parents, "-m", f"Experiment configs\n\n{subjects}"
    ).strip()

    worktree = branch_worktree(dev_branch)
    if worktree:
        require_clean(worktree, f"{experiments} not updated")
    run("git", "update-ref", f"refs/heads/{experiments}", new_tip, old_tip or "0" * 40)
    move_branch(dev_branch, built_tip)
    print(f"{experiments} -> {new_tip[:11]}; {dev_branch} -> {built_tip[:11]}")
    print(
        f"next: git-manager switch {EXPERIMENTS}, launch, then: git push origin {experiments}"
    )
    return 0


def experiments(args):
    dev_branch = env("DEV_BRANCH")
    if args.action == "add":
        return experiments_add(dev_branch)
    print(experiments_line(dev_branch))
    return 0
