{ config, lib, ... }:
let
  themes = {
    catppuccin-latte = import ./catppuccin-latte.nix;
    catppuccin-frappe = import ./catppuccin-frappe.nix;
    catppuccin-macchiato = import ./catppuccin-macchiato.nix;
    catppuccin-mocha = import ./catppuccin-mocha.nix;
    solarized-dark = import ./solarized-dark.nix;
    solarized-light = import ./solarized-light.nix;
  };
  theme = themes.${config.dotfiles.theme};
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
  options.dotfiles.theme = lib.mkOption {
    type = lib.types.enum (builtins.attrNames themes);
    default = "catppuccin-mocha";
    description = "Color scheme for Kitty, Neovim, and the Zsh prompt.";
  };

  config.xdg.configFile = {
    "home-manager-theme/palette.json".text = builtins.toJSON theme;
    "home-manager-theme/kitty.conf".text = ''
      background ${colors.base}
      foreground ${colors.text}
      cursor ${colors.rosewater}
      selection_background ${colors.surface2}
      selection_foreground ${colors.text}
      ${lib.concatStringsSep "\n" (lib.imap0 (index: color: "color${toString index} ${color}") ansi)}
    '';
    "home-manager-theme/palette.zsh".text = ''
      typeset -gA dotfiles_prompt_colors
      dotfiles_prompt_colors=(
        ${lib.concatStringsSep "\n" (
          lib.mapAttrsToList (name: color: "${name} ${lib.escapeShellArg color}") colors
        )}
      )
    '';
  };
}
