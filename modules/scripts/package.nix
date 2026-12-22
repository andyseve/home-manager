{
  coreutils,
  gh,
  git,
  lib,
  python3,
  symlinkJoin,
  writeShellApplication,
}:
let
  pyproject = builtins.fromTOML (builtins.readFile ./pyproject.toml);
  pyprojectHash = builtins.hashFile "sha256" ./pyproject.toml;
  # Dependency names must match nixpkgs python package attributes.
  python = python3.withPackages (ps: map (name: ps.${name}) pyproject.project.dependencies);

  launcher =
    name: entryPoint:
    let
      parts = lib.splitString ":" entryPoint;
      module = builtins.elemAt parts 0;
      function = builtins.elemAt parts 1;
    in
    writeShellApplication {
      inherit name;
      runtimeInputs = [
        coreutils
        gh
        git
        python
      ];
      # Run sources from the live checkout when present so edits apply without a rebuild;
      # the environment only matches the pyproject.toml it was built from.
      text = ''
        local_root="$HOME/.config/home-manager/modules/scripts"
        if [[ -f "$local_root/pyproject.toml" ]]; then
          if [[ "$(sha256sum "$local_root/pyproject.toml" | cut -d' ' -f1)" != ${pyprojectHash} ]]; then
            echo "$local_root/pyproject.toml changed since the last build; run home-manager switch" >&2
            exit 1
          fi
          src="$local_root/src"
        else
          src=${./src}
        fi

        export PYTHONPATH="$src" PYTHONDONTWRITEBYTECODE=1
        exec python -c 'import sys; sys.argv[0] = "${name}"; from ${module} import ${function}; sys.exit(${function}())' "$@"
      '';
    };
in
symlinkJoin {
  name = pyproject.project.name;
  paths = lib.mapAttrsToList launcher pyproject.project.scripts;
}
