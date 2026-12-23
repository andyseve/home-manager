"""Manage a project's branches, pull requests, and worktrees.

`build-dev` builds a fresh snapshot from origin/main and the eligible branches in
$REPORTS/pull_requests/branches.yaml, then records it on $DEV_BRANCH.
Working branches use $DEV_BRANCH_<task>. Track $DEV_BRANCH_config like any other
working branch and commit project configs there.
"""

import argparse

from git_manager import dev, status, switch, sync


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
        help="record a fresh snapshot of main and listed branches on $DEV_BRANCH",
        description=dev.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ).set_defaults(handler=dev.build_dev)

    switch_parser = commands.add_parser(
        "switch",
        help="print the worktree of $DEV_BRANCH_<suffix> or $DEV_BRANCH (no suffix)",
        description=switch.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    switch_parser.set_defaults(handler=switch.switch)
    switch_parser.add_argument("target", nargs="?", metavar="<suffix>")

    args, extra = parser.parse_known_args()
    if args.handler is status.list_branches:
        args.git_log_args = extra
    elif extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    return args.handler(args)
