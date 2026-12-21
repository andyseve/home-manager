"""Manage a project's dev and experiments branches.

$DEV_BRANCH (`<user>-<project>` or `<user>/<project>`) is origin/main with every branch in
$REPORTS/pull_requests/branches.yaml merged in, except those marked `skip_dev: true` and those missing
locally or already on origin/main. Working branches are `$DEV_BRANCH_<task>`.

$DEV_BRANCH-experiments holds experiment configs. It only ever gains commits, has no worktree of its
own, starts from origin/main, and each of its commits has the dev tip it ran on as second parent. Configs are committed on the
dev branch, then moved onto it with `experiments add`; they may only touch $EXPERIMENT_PATHS
(colon-separated repo paths).
"""

import argparse
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from git_utils.pull_request_tracker import display_path, run

BASE = "origin/main"
EXPERIMENTS = "experiments"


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


def env(name):
    value = os.environ.get(name)
    if not value:
        sys.exit(f"{name} is not set")
    return value


def experiments_branch(dev_branch):
    return f"{dev_branch}-{EXPERIMENTS}"


def git_ok(*cmd, cwd=None):
    return subprocess.run(("git", *cmd), cwd=cwd, capture_output=True).returncode == 0


def exists(ref):
    return git_ok("rev-parse", "--verify", "--quiet", ref)


def is_ancestor(ancestor, descendant):
    return git_ok("merge-base", "--is-ancestor", ancestor, descendant)


def count(revisions):
    return int(run("git", "rev-list", "--count", *revisions))


def list_worktrees():
    worktrees = []
    for block in run("git", "worktree", "list", "--porcelain").strip().split("\n\n"):
        fields = dict(line.split(" ", 1) for line in block.splitlines() if " " in line)
        branch = fields.get("branch", "").removeprefix("refs/heads/") or None
        worktrees.append(Worktree(Path(fields["worktree"]), branch, fields.get("HEAD", "")))
    return worktrees


def branch_worktree(branch):
    return next((w.path for w in list_worktrees() if w.branch == branch), None)


def dev_worktree(dev_branch):
    """The worktree on the dev branch, or the one detached on the experiments branch."""
    path = branch_worktree(dev_branch)
    if path:
        return path
    experiments = experiments_branch(dev_branch)
    if not exists(f"refs/heads/{experiments}"):
        return None
    detached = [w for w in list_worktrees() if w.branch is None and w.head]
    return next((w.path for w in detached if is_ancestor(w.head, experiments) and not is_ancestor(w.head, BASE)), None)


def require_clean(worktree, action):
    if run("git", "status", "--porcelain", "--untracked-files=no", cwd=worktree).strip():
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
            branches.append(Branch(name, topic["name"], fields.get("pr"), bool(fields.get("skip_dev"))))
    return branches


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
    return run("git", "rev-list", "--first-parent", "--no-merges", dev_branch, "--not", BASE).split()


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
            cause = f"rebase it onto {BASE}" if main_conflicts else "it conflicts with branches merged before it"
            print(f"FLAG: {branch.name}: merge conflicts ({cause}):", file=sys.stderr)
            for path in conflicts:
                print(f"  {path}", file=sys.stderr)
            print(f"{dev_branch} left unchanged", file=sys.stderr)
            return 1
        message = f"Merge branch '{branch.name}' into {dev_branch}"
        tip = run("git", "commit-tree", tree, "-p", tip, "-p", branch.name, "-m", message).strip()
        print(f"merge {branch.name}")

    worktree = move_branch(dev_branch, tip)
    where = f" in {display_path(worktree)}" if worktree else ""
    print(f"{dev_branch} -> {tip[:11]}{where}")
    return 0


def push_status(branch):
    remote = f"refs/remotes/origin/{branch}"
    if not exists(remote):
        return "not pushed"
    unpushed = count([branch, "--not", remote])
    return f"{unpushed} unpushed" if unpushed else ""


def branch_status(branch, dev_branch, worktrees):
    parts = [f"#{branch.pull_request}" if branch.pull_request else "no PR", f"[{branch.topic}]"]
    if branch.name in worktrees:
        parts.append(display_path(worktrees[branch.name]))
    behind = count([f"{branch.name}..{BASE}"])
    if behind:
        parts.append(f"{behind} behind main")
    parts.append(push_status(branch.name))
    if not is_ancestor(branch.name, dev_branch):
        parts.append(f"NOT IN {dev_branch}")
    return "  ".join(p for p in parts if p)


def experiments_line(dev_branch):
    experiments = experiments_branch(dev_branch)
    if not exists(f"refs/heads/{experiments}"):
        return f"{experiments}  (does not exist yet)"
    tip = run("git", "log", "-1", "--format=%h %s", experiments).strip()
    runs = count(["--first-parent", experiments, "--not", BASE])
    return "  ".join(p for p in (experiments, tip, f"{runs} config commits", push_status(experiments)) if p)


def list_branches(args):
    dev_branch, reports = env("DEV_BRANCH"), env("REPORTS")
    active, skipped = split_active(listed_branches(reports), dev_branch)
    worktrees = {w.branch: w.path for w in list_worktrees() if w.branch}
    if active:
        graph = ("git", "log", "--graph", "--oneline", "--decorate", "--boundary", *args.git_log_args)
        subprocess.run((*graph, *(b.name for b in active), "--not", BASE), check=True)
        print()
    for branch in active:
        print(f"{branch.name}  {branch_status(branch, dev_branch, worktrees)}")
    if not exists(f"refs/heads/{dev_branch}"):
        print(f"{dev_branch} does not exist yet")
    for sha in direct_commits(dev_branch):
        print(f"! {run('git', 'log', '-1', '--format=%h %s', sha).strip()} (made on {dev_branch} directly)")
    print(experiments_line(dev_branch))
    for message in skipped:
        print(f"skip {message}")
    return 0


def switch(args):
    dev_branch = env("DEV_BRANCH")
    if args.target == EXPERIMENTS:
        experiments = experiments_branch(dev_branch)
        if not exists(f"refs/heads/{experiments}"):
            sys.exit(f"{experiments} does not exist yet; create it with `git-manager {EXPERIMENTS} add`")
        worktree = dev_worktree(dev_branch) or sys.exit(f"no worktree has {dev_branch} checked out")
        require_clean(worktree, f"not switched to {experiments}")
        run("git", "switch", "--quiet", "--detach", experiments, cwd=worktree)
    elif args.target is None:
        worktree = dev_worktree(dev_branch) or sys.exit(f"no worktree has {dev_branch} checked out")
        if branch_worktree(dev_branch) != worktree:
            require_clean(worktree, f"not switched to {dev_branch}")
            run("git", "switch", "--quiet", dev_branch, cwd=worktree)
    else:
        branch = f"{dev_branch}_{args.target}"
        worktree = branch_worktree(branch) or sys.exit(f"no worktree has {branch} checked out")
    print(worktree)
    return 0


def changed_paths(old, new):
    return run("git", "diff", "--name-only", old, new).split()


def under(path, prefixes):
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in prefixes)


def overlay_tree(dev_tip, experiments_tip, paths):
    """Tree of dev_tip plus the files under paths that only experiments_tip has."""
    with tempfile.TemporaryDirectory() as tmp:
        index_env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def git(*cmd, stdin=None):
            return subprocess.run(("git", *cmd), env=index_env, input=stdin, check=True, capture_output=True, text=True).stdout

        git("read-tree", dev_tip)
        if experiments_tip:
            on_dev = set(git("ls-files", "--", *paths).splitlines())
            entries = git("ls-tree", "-r", "--full-tree", experiments_tip, "--", *paths).splitlines()
            missing = [e for e in entries if e.split("\t", 1)[1] not in on_dev]
            if missing:
                git("update-index", "--index-info", stdin="\n".join(missing) + "\n")
        return git("write-tree").strip()


def experiments_add(dev_branch):
    paths = [p for p in env("EXPERIMENT_PATHS").split(":") if p]
    experiments = experiments_branch(dev_branch)
    remote = f"refs/remotes/origin/{experiments}"
    if branch_worktree(experiments):
        sys.exit(f"{experiments} is checked out in {display_path(branch_worktree(experiments))}; it must have no worktree")

    direct = direct_commits(dev_branch)
    if not direct:
        sys.exit(f"{dev_branch} has no commits made on it directly; commit the configs there first")
    if run("git", "rev-list", "--first-parent", f"--max-count={len(direct)}", dev_branch).split() != direct:
        sys.exit(f"{dev_branch} has direct commits below its merges; rebuild it after moving them")
    built_tip = run("git", "rev-parse", f"{direct[-1]}^").strip()
    outside = [p for p in changed_paths(built_tip, dev_branch) if not under(p, paths)]
    if outside:
        sys.exit("config commits touch files outside $EXPERIMENT_PATHS:\n" + "\n".join(f"  {p}" for p in outside))

    old_tip = run("git", "rev-parse", experiments).strip() if exists(f"refs/heads/{experiments}") else None
    if exists(remote) and not (old_tip and is_ancestor(remote, old_tip)):
        sys.exit(f"local {experiments} does not contain origin/{experiments}; fetch and fast-forward it first")

    dev_tip = run("git", "rev-parse", dev_branch).strip()
    tree = overlay_tree(dev_tip, old_tip, paths)
    subjects = run("git", "log", "--reverse", "--format=%s", f"{built_tip}..{dev_tip}").strip()
    first_parent = old_tip or run("git", "rev-parse", BASE).strip()
    parents = ["-p", first_parent, "-p", dev_tip]
    new_tip = run("git", "commit-tree", tree, *parents, "-m", f"Experiment configs\n\n{subjects}").strip()

    worktree = branch_worktree(dev_branch)
    if worktree:
        require_clean(worktree, f"{experiments} not updated")
    run("git", "update-ref", f"refs/heads/{experiments}", new_tip, old_tip or "0" * 40)
    move_branch(dev_branch, built_tip)
    print(f"{experiments} -> {new_tip[:11]}; {dev_branch} -> {built_tip[:11]}")
    print(f"next: git-manager switch {EXPERIMENTS}, launch, then: git push origin {experiments}")
    return 0


def experiments(args):
    dev_branch = env("DEV_BRANCH")
    if args.action == "add":
        return experiments_add(dev_branch)
    print(experiments_line(dev_branch))
    return 0


def main():
    parser = argparse.ArgumentParser(prog="git-manager", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)

    list_parser = commands.add_parser("list", help="branch tree beyond origin/main, then a status line per branch")
    list_parser.set_defaults(handler=list_branches)

    build_parser = commands.add_parser("build-dev", help="rebuild $DEV_BRANCH; unchanged on a merge conflict")
    build_parser.set_defaults(handler=build_dev)

    switch_parser = commands.add_parser(
        "switch",
        help="print the worktree of $DEV_BRANCH_<suffix>, of $DEV_BRANCH (no suffix), or detach the dev worktree on experiments",
    )
    switch_parser.add_argument("target", nargs="?", metavar=f"<suffix>|{EXPERIMENTS}")
    switch_parser.set_defaults(handler=switch)

    experiments_parser = commands.add_parser(EXPERIMENTS, help="show the experiments branch; `add` moves config commits from dev onto it")
    experiments_parser.add_argument("action", nargs="?", choices=["add"])
    experiments_parser.set_defaults(handler=experiments)

    args, extra = parser.parse_known_args()
    if args.handler is list_branches:
        args.git_log_args = extra
    elif extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    return args.handler(args)
