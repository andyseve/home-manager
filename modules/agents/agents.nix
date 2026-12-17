{
  config,
  lib,
  pkgs,
  ...
}:
let
  home = config.home.homeDirectory;
  localSource = "${home}/.config/home-manager/modules/agents/skills";
  storeSource = ./skills;
  skills = [ "pr-tracker" ];
  skillTargets = [
    "${home}/.claude/skills"
    "${home}/.codex/skills"
  ];
  prTracker = pkgs.writeShellApplication {
    name = "pr-tracker";
    runtimeInputs = [
      (pkgs.python3.withPackages (ps: [ ps.pyyaml ]))
      pkgs.gh
      pkgs.git
    ];
    text = ''
      exec python3 ${./scripts/pr_tracker.py} "$@"
    '';
  };
in
{
  home.packages = [ prTracker ];

  # Link each skill on its own: the skill directories also hold skills managed elsewhere.
  home.activation.linkAgentSkills = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    local_source=${lib.escapeShellArg localSource}
    store_source=${lib.escapeShellArg storeSource}

    for skill in ${lib.concatMapStringsSep " " lib.escapeShellArg skills}; do
      if [ -f "$local_source/$skill/SKILL.md" ]; then
        source_path="$local_source/$skill"
      else
        source_path="$store_source/$skill"
      fi

      for target in ${lib.concatMapStringsSep " " lib.escapeShellArg skillTargets}; do
        destination="$target/$skill"
        if [ -e "$destination" ] && [ ! -L "$destination" ]; then
          echo "agent skill target exists and is not a symlink: $destination" >&2
          exit 1
        fi
        $DRY_RUN_CMD mkdir -p "$target"
        $DRY_RUN_CMD ln -sfn "$source_path" "$destination"
      done
    done
  '';
}
