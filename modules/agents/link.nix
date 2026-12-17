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

    link_skill() {
      local skill="$1" target="$2"
      local destination="$target/''${skill##*/}"
      if [[ -e "$destination" && ! -L "$destination" ]]; then
        echo "agent skill target exists and is not a symlink: $destination" >&2
        exit 1
      fi
      mkdir -p "$target"
      ln -sfn "$skill" "$destination"
    }

    link_skills() {
      local target="$1" skill
      for skill in "$public_skills"/*/; do
        link_skill "''${skill%/}" "$target"
      done
      for skill in "$work_skills"/*/; do
        skill="''${skill%/}"
        if [[ -e "$public_skills/''${skill##*/}" ]]; then
          echo "work skill has the same name as a public skill: $skill" >&2
          exit 1
        fi
        link_skill "$skill" "$target"
      done
    }

    link_skills "$HOME/.claude/skills"
    link_skills "$HOME/.codex/skills"
  '';
}
