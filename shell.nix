# The shells and linters that zoxide v0.11.0 tests with, in the versions it pins.
{ pkgs ? import (builtins.fetchTarball
  "https://github.com/NixOS/nixpkgs/archive/ec9ef366451af88284d7dfd18ee017b7e86a0710.tar.gz") { } }:
pkgs.mkShellNoCC {
  packages = [
    pkgs.bash
    pkgs.dash
    pkgs.elvish
    pkgs.fish
    pkgs.nushell
    pkgs.powershell
    pkgs.tcsh
    pkgs.xonsh
    pkgs.zsh

    pkgs.python3Packages.black
    pkgs.python3Packages.mypy
    pkgs.python3Packages.pylint
    pkgs.shellcheck
    pkgs.shfmt
  ];
  ZOXIDE_TEST_ALL = "1";
}
