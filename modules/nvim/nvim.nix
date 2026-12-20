{
  config,
  lib,
  pkgs,
  ...
}:
let
  repoRoot = "${config.home.homeDirectory}/.config/home-manager";
  localSource = "${repoRoot}/modules/nvim/config";
  storeSource = ./config;
  nvimTarget = "${config.xdg.configHome}/nvim";
in
{
  programs.neovim = {
    enable = true;
    extraPackages = with pkgs; [
      ccls
      haskell-language-server
      lua-language-server
      pyright
      rust-analyzer
    ];
  };

  home.activation.linkNvimConfig = lib.hm.dag.entryBetween [ "linkGeneration" ] [ "writeBoundary" ] ''
    local_source=${lib.escapeShellArg localSource}
    store_source=${lib.escapeShellArg storeSource}
    target=${lib.escapeShellArg nvimTarget}

    if [ -f "$local_source/init.lua" ] ${
      lib.optionalString (
        config ? dotfiles.theme
      ) "&& grep -Fq '/palette\"' \"$local_source/lua/config/themes/init.lua\""
    }; then
      source="$local_source"
    else
      source="$store_source"
    fi

    ${lib.optionalString (config ? dotfiles.theme) ''
      # Keep the config directory writable for Home Manager's palette links.
      replacing_target=false
      if [ -L "$target" ]; then
        replacing_target=true
        $DRY_RUN_CMD unlink "$target"
      fi
      $DRY_RUN_CMD mkdir -p "$target"
      for entry in "$source"/*; do
        destination="$target/''${entry##*/}"
        if [ "$replacing_target" = false ] && [ -e "$destination" ] && [ ! -L "$destination" ]; then
          echo "nvim config target already exists: $destination" >&2
          exit 1
        fi
        $DRY_RUN_CMD ln -sfn "$entry" "$destination"
      done
    ''}
    ${lib.optionalString (!(config ? dotfiles.theme)) ''
      if [ -e "$target" ] && [ ! -L "$target" ]; then
        echo "nvim config target exists and is not a symlink: $target" >&2
        exit 1
      fi

      $DRY_RUN_CMD mkdir -p "$(dirname "$target")"
      $DRY_RUN_CMD ln -sfn "$source" "$target"
    ''}
  '';
}
