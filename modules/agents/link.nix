{ writeShellApplication }:
writeShellApplication {
  name = "link-agents";
  # Work skills are found at runtime so they never enter the world-readable nix store.
  text = ''
    shopt -s nullglob

    local_skills="$HOME/.config/home-manager/modules/agents/skills"
    if [[ -d "$local_skills" ]]; then
      public_skills="$local_skills"
    else
      public_skills=${./skills}
    fi
    work_skills="''${XDG_CONFIG_HOME:-$HOME/.config}/work/agents/skills"
    state_dir="''${XDG_STATE_HOME:-$HOME/.local/state}/link-agents"

    declare -A sources=()
    for skill in "$public_skills"/*/; do
      skill="''${skill%/}"
      sources["''${skill##*/}"]="$skill"
    done
    for skill in "$work_skills"/*/; do
      skill="''${skill%/}"
      if [[ -v "sources[''${skill##*/}]" ]]; then
        echo "work skill has the same name as a public skill: $skill" >&2
        exit 1
      fi
      sources["''${skill##*/}"]="$skill"
    done

    # The manifest lists the links this script created in a target; every other entry is the user's.
    link_skills() {
      local target="$1" manifest="$2" name destination
      local -A owned=()
      if [[ -f "$manifest" ]]; then
        while IFS= read -r name; do
          if [[ -n "$name" ]]; then
            owned["$name"]=1
          fi
        done <"$manifest"
      fi

      for name in "''${!sources[@]}"; do
        destination="$target/$name"
        if [[ -L "$destination" ]]; then
          if [[ ! -v "owned[$name]" && "$(readlink "$destination")" != "''${sources[$name]}" ]]; then
            echo "agent skill link exists and is not managed by link-agents: $destination" >&2
            exit 1
          fi
        elif [[ -e "$destination" ]]; then
          echo "agent skill target exists and is not a symlink: $destination" >&2
          exit 1
        fi
      done

      for name in "''${!owned[@]}"; do
        if [[ ! -v "sources[$name]" && -L "$target/$name" ]]; then
          rm "$target/$name"
        fi
      done

      mkdir -p "$target" "''${manifest%/*}"
      for name in "''${!sources[@]}"; do
        ln -sfn "''${sources[$name]}" "$target/$name"
      done
      printf '%s\n' "''${!sources[@]}" >"$manifest"
    }

    link_skills "$HOME/.claude/skills" "$state_dir/claude"
    link_skills "$HOME/.codex/skills" "$state_dir/codex"
  '';
}
