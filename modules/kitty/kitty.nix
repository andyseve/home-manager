{
  config,
  lib,
  pkgs,
  ...
}:
let
  repoRoot = "${config.home.homeDirectory}/.config/home-manager";
  localSource = "${repoRoot}/modules/kitty/config";
  storeSource = ./config;
  kittyTarget = "${config.xdg.configHome}/kitty";
in
{
  home.packages = [ pkgs.kitty ];

  home.activation.linkKittyConfig =
    lib.hm.dag.entryBetween [ "linkGeneration" ] [ "writeBoundary" ]
      ''
        local_source=${lib.escapeShellArg localSource}
        store_source=${lib.escapeShellArg storeSource}
        target=${lib.escapeShellArg kittyTarget}

        if [ -f "$local_source/kitty.conf" ] ${
          lib.optionalString (
            config ? dotfiles.theme
          ) "&& grep -Fq 'palette/active/kitty.conf' \"$local_source/kitty.conf\""
        }; then
          source="$local_source"
        else
          source="$store_source"
        fi

        # Kitty resolves relative palette includes through the config directory.
        # Replace the old directory symlink so those includes stay under XDG_CONFIG_HOME.
        replacing_target=false
        if [ -L "$target" ]; then
          replacing_target=true
          $DRY_RUN_CMD unlink "$target"
        fi
        $DRY_RUN_CMD mkdir -p "$target"

        config_file="$target/kitty.conf"
        if [ "$replacing_target" = false ] && [ -e "$config_file" ] && [ ! -L "$config_file" ]; then
          echo "kitty config target exists and is not a symlink: $config_file" >&2
          exit 1
        fi

        $DRY_RUN_CMD ln -sfn "$source/kitty.conf" "$config_file"
      '';
}
