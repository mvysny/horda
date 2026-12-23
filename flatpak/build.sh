#!/bin/bash
# Builds Horda's Flatpak into one file, FOLDER/horda.flatpak, with whatever else the build leaves
# there. It needs flatpak and flatpak-builder, and fetches the SDK, some 4 GB, from Flathub, for this
# user alone; best in a VM, such as `tests/vms/vms`' Ubuntu.
# Usage: flatpak/build.sh [--checkout] FOLDER
#   --checkout   Horda as this checkout has it committed, not as the manifest names it
set -euo pipefail
id=io.github.mvysny.Horda
here=$(cd "$(dirname "$0")" && pwd)
checkout=
if [ "${1-}" = --checkout ]; then checkout=yes; shift; fi
[ $# = 1 ] || { sed -n '2,/^set/{/^#/s/^# \?//p}' "$0" >&2; exit 2; }
mkdir -p "$1"
cd "$1"
cp "$here/$id.yml" "$here/fzf-modules.json" .
if [ -n "$checkout" ]; then
    root=$(git -C "$here" rev-parse --show-toplevel)
    commit=$(git -C "$here" rev-parse HEAD)
    sed -i "/url: .*mvysny\/horda\.git/{s|url: .*|url: file://$root|;n;s|commit: .*|commit: $commit|}" "$id.yml"
fi
flathub=https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak remote-add --user --if-not-exists flathub "$flathub"
# Which also updates them: the page engine comes from Flathub's BaseApp, at whatever fixes it has.
flatpak-builder --user --install-deps-from=flathub --force-clean --disable-rofiles-fuse \
    ${HORDA_FLATPAK_KEY:+--gpg-sign="$HORDA_FLATPAK_KEY"} --repo=repo build "$id.yml"
# With Flathub's address in it, so that installing it fetches the runtime.
flatpak build-bundle --runtime-repo="$flathub" repo horda.flatpak "$id" stable
sha256sum horda.flatpak
