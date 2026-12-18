{
  description = "Home Manager configuration for Anish Sevekari";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-25.11";
    treefmt-nix.url = "github:numtide/treefmt-nix";
    treefmt-nix.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    inputs:
    let
      supportedSystems = [
        "aarch64-darwin"
        "aarch64-linux"
        "x86_64-darwin"
        "x86_64-linux"
      ];
      forAllSystems = inputs.nixpkgs.lib.genAttrs supportedSystems;
    in
    rec {
      packages = forAllSystems (
        system:
        let
          pkgs = import inputs.nixpkgs { inherit system; };
          scripts = pkgs.callPackage ./modules/scripts/package.nix { };
        in
        {
          inherit scripts;

          zsh = pkgs.writeShellApplication {
            name = "zsh";
            runtimeInputs = [
              pkgs.git
              pkgs.zsh
              scripts
            ];
            text = ''
              local_config="$HOME/.config/home-manager/modules/zsh/config"
              if [[ -f "$local_config/.zshrc" ]]; then
                export ZDOTDIR="$local_config"
              else
                export ZDOTDIR=${./modules/zsh/config}
              fi

              exec ${pkgs.zsh}/bin/zsh "$@"
            '';
          };

          nvim = pkgs.writeShellApplication {
            name = "nvim";
            runtimeInputs = [
              pkgs.fd
              pkgs.git
              pkgs.gnumake
              pkgs.neovim
              pkgs.ripgrep
              pkgs.stdenv.cc
            ];
            text = ''
              local_config="$HOME/.config/home-manager/modules/nvim/config"
              if [[ -f "$local_config/init.lua" ]]; then
                export AS_NVIM_CONFIG="$local_config"
              else
                export AS_NVIM_CONFIG=${./modules/nvim/config}
              fi

              exec ${pkgs.neovim}/bin/nvim \
                --cmd "execute \"set runtimepath^=\" . fnameescape(\$AS_NVIM_CONFIG)" \
                -u "$AS_NVIM_CONFIG/init.lua" \
                "$@"
            '';
          };
        }
      );

      apps = forAllSystems (system: {
        default = {
          type = "app";
          program = "${packages.${system}.zsh}/bin/zsh";
        };
        zsh = {
          type = "app";
          program = "${packages.${system}.zsh}/bin/zsh";
        };
        nvim = {
          type = "app";
          program = "${packages.${system}.nvim}/bin/nvim";
        };
        agents = {
          type = "app";
          program = "${
            inputs.nixpkgs.legacyPackages.${system}.callPackage ./modules/agents/link.nix { }
          }/bin/link-agents";
        };
      });

      checks = forAllSystems (
        system:
        let
          pkgs = inputs.nixpkgs.legacyPackages.${system};
          linkAgents = pkgs.callPackage ./modules/agents/link.nix { };
        in
        {
          link-agents = pkgs.runCommand "link-agents-test" { } ''
            ${pkgs.bash}/bin/bash ${./modules/agents/link_test.sh} ${linkAgents}/bin/link-agents
            touch $out
          '';
        }
      );

      homeModules = {
        default = ./modules/default.nix;
        agents = ./modules/agents/agents.nix;
        kitty = ./modules/kitty/kitty.nix;
        nvim = ./modules/nvim/nvim.nix;
        vscode = ./modules/vscode/vscode.nix;
        zsh = ./modules/zsh/zsh.nix;
      };
      formatter = forAllSystems (
        system:
        (inputs.treefmt-nix.lib.evalModule inputs.nixpkgs.legacyPackages.${system} ./treefmt.nix)
        .config.build.wrapper
      );
    };
}
