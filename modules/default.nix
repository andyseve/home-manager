{
  imports = [
    ../themes
    ./zsh/zsh.nix
    ./nvim/nvim.nix
    ./kitty/kitty.nix
    ./agents/agents.nix
  ];

  # Track the Home Manager release this config was first written against.
  home.stateVersion = "24.11";

  programs.home-manager.enable = true;
}
