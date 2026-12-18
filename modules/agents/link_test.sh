#!/usr/bin/env bash
# Usage: link_test.sh <path to link-agents>
set -euo pipefail

link_agents="$1"
HOME="$(mktemp -d)"
export HOME
unset XDG_CONFIG_HOME XDG_STATE_HOME

public="$HOME/.config/home-manager/modules/agents/skills"
work="$HOME/.config/work/agents/skills"
mkdir -p "$public/demo" "$work/work-a" "$HOME/elsewhere"

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

expect_link() {
  if [[ ! -L "$1" || "$(readlink "$1")" != "$2" ]]; then
    fail "$1 should link to $2"
  fi
}

expect_failure() {
  if "$link_agents" 2>/dev/null; then
    fail "link-agents should fail: $1"
  fi
}

# Rule 1: links go from the agent skill dirs to the sources, never back.
"$link_agents"
for agent in .claude .codex; do
  expect_link "$HOME/$agent/skills/demo" "$public/demo"
  expect_link "$HOME/$agent/skills/work-a" "$work/work-a"
done
if [[ -n "$(find "$public" "$work" -type l)" ]]; then
  fail "symlinks were created inside the skill sources"
fi

# Rule 2: links made by link-agents are replaced; a user's link elsewhere is rejected and kept.
moved_work="$HOME/moved-config/work/agents/skills"
mkdir -p "$moved_work/work-a"
XDG_CONFIG_HOME="$HOME/moved-config" "$link_agents"
expect_link "$HOME/.claude/skills/work-a" "$moved_work/work-a"

ln -s "$HOME/elsewhere" "$HOME/.codex/skills/mine"
mkdir "$work/mine"
expect_failure "a user's link has the name of a skill"
expect_link "$HOME/.codex/skills/mine" "$HOME/elsewhere"
rmdir "$work/mine"

# Rule 3: a real file or folder where a link would go is an error and is kept.
mkdir "$HOME/.claude/skills/blocked"
mkdir "$work/blocked"
expect_failure "a folder has the name of a skill"
if [[ -L "$HOME/.claude/skills/blocked" || ! -d "$HOME/.claude/skills/blocked" ]]; then
  fail "the folder in the way was changed"
fi

echo "link-agents tests passed"
