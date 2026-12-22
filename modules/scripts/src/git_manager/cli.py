"""Manage a project's branches, PRs, and dev and experiments branches.

$DEV_BRANCH (`<user>-<project>` or `<user>/<project>`) is origin/main with every branch in
$REPORTS/pull_requests/branches.yaml merged in, except those marked `skip_dev: true` and those missing
locally or already on origin/main. Working branches are `$DEV_BRANCH_<task>`.

$DEV_BRANCH-experiments holds experiment configs. It only ever gains commits, has no worktree of its
own, starts from origin/main, and each of its commits has the dev tip it ran on as second parent. Configs are committed on the
dev branch, then moved onto it with `experiments add`; they may only touch $EXPERIMENT_PATHS
(colon-separated repo paths).
"""

import argparse

from git_manager import dev, experiments, status, switch, sync
from git_manager.dev import EXPERIMENTS


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="git-manager",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(required=True)

    sync_parser = commands.add_parser(
        "sync",
        help="write pull_requests.md and <branch>.md notes from branches.yaml and GitHub",
        description=sync.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sync_parser.set_defaults(handler=sync.sync)
    sync_parser.add_argument(
        "--force-sync-desc",
        action="store_true",
        help="overwrite local description blocks that differ from GitHub",
    )

    commands.add_parser(
        "list",
        help="branch tree beyond origin/main, then a status line per branch",
        description=status.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ).set_defaults(handler=status.list_branches)

    commands.add_parser(
        "build-dev",
        help="rebuild $DEV_BRANCH; unchanged on a merge conflict",
        description=dev.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ).set_defaults(handler=dev.build_dev)

    switch_parser = commands.add_parser(
        "switch",
        help="print the worktree of $DEV_BRANCH_<suffix>, of $DEV_BRANCH (no suffix), or detach the dev worktree on experiments",
        description=switch.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    switch_parser.set_defaults(handler=switch.switch)
    switch_parser.add_argument("target", nargs="?", metavar=f"<suffix>|{EXPERIMENTS}")

    experiments_parser = commands.add_parser(
        EXPERIMENTS,
        help="show the experiments branch; `add` moves config commits from dev onto it",
        description=experiments.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    experiments_parser.set_defaults(handler=experiments.experiments)
    experiments_parser.add_argument("action", nargs="?", choices=["add"])

    args, extra = parser.parse_known_args()
    if args.handler is status.list_branches:
        args.git_log_args = extra
    elif extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    return args.handler(args)
