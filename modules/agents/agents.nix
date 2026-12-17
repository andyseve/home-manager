{ lib, pkgs, ... }:
let
  linkAgents = pkgs.callPackage ./link.nix { };
in
{
  home.activation.linkAgents = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    $DRY_RUN_CMD ${linkAgents}/bin/link-agents
  '';
}
