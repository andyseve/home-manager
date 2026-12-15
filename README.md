# Home Manager configuration

This flake exposes reusable Home Manager modules and portable shell and editor packages.

## Full profile

The system flake defines the named host profiles and activates the matching home profile on system switches. It also exposes each profile for standalone Home Manager builds and switches.

```sh
home-manager switch --flake github:andyseve/nixos#stranger@ziraeal
```

## Standalone default profile

To use the default Zsh, Neovim, and Kitty configuration on its own, create a
`flake.nix` in a separate directory with the following contents. This example
uses `stranger` on Apple Silicon macOS. Set the system, username, and home
directory to match your machine.

```nix
{
  inputs = {
    dotfiles.url = "github:andyseve/home-manager";
    nixpkgs.follows = "dotfiles/nixpkgs";
    home-manager.url = "github:nix-community/home-manager/release-25.11";
    home-manager.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    { dotfiles, nixpkgs, home-manager, ... }:
    {
      homeConfigurations.default = home-manager.lib.homeManagerConfiguration {
        pkgs = nixpkgs.legacyPackages.aarch64-darwin;
        modules = [
          dotfiles.homeModules.default
          {
            home.username = "stranger";
            home.homeDirectory = "/Users/stranger";
          }
        ];
      };
    };
}
```

Run this from the directory containing that flake. The command uses upstream
Home Manager's CLI, so it also works on a first install.

```sh
nix run github:nix-community/home-manager/release-25.11 -- switch --flake .#default
```

If you already have the CLI installed, you can use
`home-manager switch --flake .#default`.

## Shared color scheme

The default home module applies one palette to Kitty, Neovim, and the Zsh
Powerlevel10k prompt. Set `dotfiles.theme` in your Home Manager configuration
(for example, alongside `home.username` in the standalone example):

```nix
dotfiles.theme = "solarized-dark";
```

Available values:

- `catppuccin-mocha` (default)
- `catppuccin-latte`
- `catppuccin-frappe`
- `catppuccin-macchiato`
- `solarized-dark`
- `solarized-light`

Run your usual Home Manager switch, then reload Kitty and open a new Zsh or
Neovim session. If you use a live checkout at `~/.config/home-manager`, update
it to a revision that includes the shared palette loaders before switching.
The named colors are defined in `themes/`. Home Manager generates each app's
palette files under its own XDG config directory, in
`kitty/palette/`, `nvim/palette/`, and
`zsh/palette/`.

To select a palette without editing the flake, use the command installed by
the default profile:

```sh
set-theme list
set-theme solarized-dark
set-theme current
set-theme reset
```

To test the selector directly, run `bash themes/set-theme.sh list`. Set
`HOME_THEME_DIR` to point it at an alternate XDG config root with the three
application palette directories when testing a theme change.

The selection persists across Home Manager switches. Use `reset` to return to
`dotfiles.theme`. Running `set-theme` from a Kitty shell reloads that Kitty
instance after a change. Restart open Zsh and Neovim sessions to pick up the
new palette. When a live checkout predates the theme selector, activation uses
the flake's bundled config for the affected apps.

## Reusable modules

The root flake exports `homeModules.default`, `homeModules.zsh`, `homeModules.nvim`, `homeModules.kitty`, and `homeModules.vscode` for use from other Home Manager, NixOS, or nix-darwin flakes.

## Portable packages and apps

Run the configured shell or editor without activating the full profile:

```sh
nix run github:andyseve/home-manager#zsh
nix run github:andyseve/home-manager#nvim -- <files>
nix profile install github:andyseve/home-manager#nvim
```

When this repository exists at `~/.config/home-manager`, the runnable apps and Home Manager activation use its config files so edits are live. Remote flake consumers fall back to the immutable store-backed copies.
