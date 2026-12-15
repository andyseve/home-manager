{
  config,
  lib,
  pkgs,
  ...
}:
let
  themes = {
    catppuccin-latte = import ./catppuccin-latte.nix;
    catppuccin-frappe = import ./catppuccin-frappe.nix;
    catppuccin-macchiato = import ./catppuccin-macchiato.nix;
    catppuccin-mocha = import ./catppuccin-mocha.nix;
    solarized-dark = import ./solarized-dark.nix;
    solarized-light = import ./solarized-light.nix;
  };
  renderTheme =
    theme:
    let
      inherit (theme) colors;
      ansi = with colors; [
        surface0
        red
        green
        yellow
        blue
        mauve
        teal
        subtext1
        overlay0
        red
        green
        yellow
        blue
        pink
        sky
        text
      ];
    in
    {
      "palette.json" = builtins.toJSON theme;
      "kitty.conf" = ''
        background ${colors.base}
        foreground ${colors.text}
        cursor ${colors.rosewater}
        selection_background ${colors.surface2}
        selection_foreground ${colors.text}
        ${lib.concatStringsSep "\n" (lib.imap0 (index: color: "color${toString index} ${color}") ansi)}
      '';
      "palette.zsh" = ''
        typeset -gA dotfiles_prompt_colors
        dotfiles_prompt_colors=(
          ${lib.concatStringsSep "\n" (
            lib.mapAttrsToList (name: color: "${name} ${lib.escapeShellArg color}") colors
          )}
        )
      '';
    };

  themeSelector = pkgs.writeShellApplication {
    name = "set-theme";
    runtimeInputs = [ pkgs.coreutils ];
    text = ''
      export HOME_THEME_DIR=${lib.escapeShellArg "${config.xdg.configHome}/home-manager-theme"}
      export HOME_THEME_DEFAULT=${lib.escapeShellArg config.dotfiles.theme}
      ${builtins.readFile ./set-theme.sh}
    '';
  };

in
{
  options.dotfiles.theme = lib.mkOption {
    type = lib.types.enum (builtins.attrNames themes);
    default = "catppuccin-mocha";
    description = "Color scheme for Kitty, Neovim, and the Zsh prompt.";
  };

  config = {
    home.packages = [ themeSelector ];
    xdg.configFile =
      lib.mapAttrs' (name: text: lib.nameValuePair "home-manager-theme/${name}" { inherit text; }) (
        renderTheme themes.${config.dotfiles.theme}
      )
      // lib.foldlAttrs (
        files: name: theme:
        files
        // lib.mapAttrs' (
          file: text: lib.nameValuePair "home-manager-theme/palettes/${name}/${file}" { inherit text; }
        ) (renderTheme theme)
      ) { } themes;
  };
}
