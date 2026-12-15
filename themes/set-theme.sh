#!/usr/bin/env bash
set -euo pipefail

config_home=${HOME_THEME_DIR:-${XDG_CONFIG_HOME:-"$HOME/.config"}}
default_theme=${HOME_THEME_DEFAULT:-catppuccin-mocha}
theme_dirs=(
  "$config_home/kitty/palette"
  "$config_home/nvim/palette"
  "$config_home/zsh/palette"
)
palette_dir="${theme_dirs[0]}/palettes"

current() {
  local active="${theme_dirs[0]}/active"
  if [[ -L "$active" && -d "$active" ]]; then
    basename "$(readlink "$active")"
  else
    printf '%s\n' "$default_theme"
  fi
}

case "${1:-current}" in
  list)
    for palette in "$palette_dir"/*; do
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

for theme_dir in "${theme_dirs[@]}"; do
  active="$theme_dir/active"
  if [[ -e "$active" && ! -L "$active" ]]; then
    printf 'Theme selection path already exists: %s\n' "$active" >&2
    exit 1
  fi
  if [[ "$1" != reset && ( "$1" == */* || "$1" == .* || ! -d "$theme_dir/palettes/$1" ) ]]; then
    printf 'Unknown or unavailable theme: %s. Run set-theme list for valid themes.\n' "$1" >&2
    exit 2
  fi
done

if [[ "$1" == reset ]]; then
  for theme_dir in "${theme_dirs[@]}"; do
    rm -f -- "$theme_dir/active"
  done
else
  selection=$(mktemp -d "${theme_dirs[0]}/.selection.XXXXXXXX")
  trap 'rm -rf -- "$selection"' EXIT
  for theme_dir in "${theme_dirs[@]}"; do
    ln -s -- "palettes/$1" "$selection/active"
    # BSD mv uses -h to replace a symlink to a directory. GNU mv uses -T.
    if mv --version >/dev/null 2>&1; then
      mv -Tf -- "$selection/active" "$theme_dir/active"
    else
      mv -fh -- "$selection/active" "$theme_dir/active"
    fi
  done
fi

printf 'Active theme: %s\n' "$(current)"
if [[ ${KITTY_PID:-} =~ ^[1-9][0-9]*$ ]]; then
  kill -USR1 "$KITTY_PID" 2>/dev/null || true
fi
