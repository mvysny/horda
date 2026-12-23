#!/bin/bash
# Builds the trial Flatpak of ../flatpak.md into one file, horda.flatpak, in the folder it is called
# from. For Ubuntu 26.04, such as `tests/vms/vms`' VM, with the packages flatpak, flatpak-builder, git,
# fzf, python3-pyte, python3-jeepney, python3-yaml and python3-wcwidth, and with Flathub's
# org.kde.Sdk, org.kde.Platform and io.qt.PySide.BaseApp, each //6.11, installed with --user.
# Usage: build.sh SOURCE.tar, where SOURCE.tar is `git archive HEAD bin/horda horda LICENSE`.
set -euo pipefail
id=io.github.mvysny.Horda
here=$(cd "$(dirname "$0")" && pwd)
rm -rf files
mkdir -p files/src files/py
tar x -C files/src -f "$1"
cp -r /usr/lib/python3/dist-packages/{pyte,jeepney,yaml,wcwidth} files/py/
cp -L /usr/bin/fzf files/fzf
cp "$here/$id.yml" .
flatpak-builder --user --force-clean --disable-rofiles-fuse --repo=repo build "$id.yml"
# With Flathub's address in it, so that installing it fetches the runtime.
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
    repo horda.flatpak "$id"
