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

from git_utils import dev, experiments, status, switch, sync
from git_utils.dev import EXPERIMENTS


def add_command(commands, name, module, handler, help_text):
    parser = commands.add_parser(
        name,
        help=help_text,
        description=module.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.set_defaults(handler=handler)
    return parser


def main():
    parser = argparse.ArgumentParser(
        prog="git-manager",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(required=True)

    sync_parser = add_command(
        commands,
        "sync",
        sync,
        sync.sync,
        "write pull_requests.md and <branch>.md notes from branches.yaml and GitHub",
    )
    sync_parser.add_argument(
        "--force-sync-desc",
        action="store_true",
        help="overwrite local description blocks that differ from GitHub",
    )

    add_command(
        commands,
        "list",
        status,
        status.list_branches,
        "branch tree beyond origin/main, then a status line per branch",
    )
    add_command(
        commands,
        "build-dev",
        dev,
        dev.build_dev,
        "rebuild $DEV_BRANCH; unchanged on a merge conflict",
    )

    switch_parser = add_command(
        commands,
        "switch",
        switch,
        switch.switch,
        "print the worktree of $DEV_BRANCH_<suffix>, of $DEV_BRANCH (no suffix), or detach the dev worktree on experiments",
    )
    switch_parser.add_argument("target", nargs="?", metavar=f"<suffix>|{EXPERIMENTS}")

    experiments_parser = add_command(
        commands,
        EXPERIMENTS,
        experiments,
        experiments.experiments,
        "show the experiments branch; `add` moves config commits from dev onto it",
    )
    experiments_parser.add_argument("action", nargs="?", choices=["add"])

    args, extra = parser.parse_known_args()
    if args.handler is status.list_branches:
        args.git_log_args = extra
    elif extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    return args.handler(args)
