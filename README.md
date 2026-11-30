# Home Manager configuration

This flake exposes reusable Home Manager modules and portable shell and editor packages.

## Full profile

The system flake defines the named host profiles and activates the matching home profile on system switches. It also exposes each profile for standalone Home Manager builds and switches.

```sh
home-manager switch --flake github:andyseve/nixos#stranger@ziraeal
```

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
