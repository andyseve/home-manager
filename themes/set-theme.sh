#!/usr/bin/env bash
set -euo pipefail

theme_dir=${HOME_THEME_DIR:-${XDG_CONFIG_HOME:-"$HOME/.config"}/home-manager-theme}
default_theme=${HOME_THEME_DEFAULT:-catppuccin-mocha}
active="$theme_dir/active"

current() {
  if [[ -L "$active" && -d "$active" ]]; then
    basename "$(readlink "$active")"
  else
    printf '%s\n' "$default_theme"
  fi
}

case "${1:-current}" in
  list)
    for palette in "$theme_dir"/palettes/*; do
      if [[ -d "$palette" ]]; then
        printf '%s\n' "${palette##*/}"
      fi
    done
    exit
    ;;
  current)
    current
    exit
    ;;
esac

if [[ -e "$active" && ! -L "$active" ]]; then
  printf 'Theme selection path already exists: %s\n' "$active" >&2
  exit 1
fi

case "$1" in
  reset)
    rm -f -- "$active"
    ;;
  *)
    if [[ "$1" == */* || "$1" == .* || ! -d "$theme_dir/palettes/$1" ]]; then
      printf 'Unknown or unavailable theme: %s. Run set-theme list for valid themes.\n' "$1" >&2
      exit 2
    fi

    selection=$(mktemp -d "$theme_dir/.selection.XXXXXXXX")
    trap 'rm -rf -- "$selection"' EXIT
    ln -s -- "palettes/$1" "$selection/active"
    # BSD mv uses -h to replace a symlink to a directory. GNU mv uses -T.
    if mv --version >/dev/null 2>&1; then
      mv -Tf -- "$selection/active" "$active"
    else
      mv -fh -- "$selection/active" "$active"
    fi
    ;;
esac

printf 'Active theme: %s\n' "$(current)"
if [[ ${KITTY_PID:-} =~ ^[1-9][0-9]*$ ]]; then
  kill -USR1 "$KITTY_PID" 2>/dev/null || true
fi
