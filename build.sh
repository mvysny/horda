#!/bin/bash
# Builds build/horda.flatpak, Horda as a Flatpak, from this checkout as it is now, uncommitted
# changes too. It deletes build/ first, and uploads nothing. What was downloaded and compiled before
# is kept in .flatpak-builder/, so that only the first build takes long; delete that as you like.
# It needs flatpak and flatpak-builder. How to make a release: RELEASING.md.
# Usage: ./build.sh [--unpacked]
#   --unpacked  stops before the one file, which takes longer than the rest: build/repo has it too,
#               for flatpak install --user $PWD/build/repo io.github.mvysny.Horda
set -euo pipefail
pack=yes
[ "${1-}" != --unpacked ] || { pack=; shift; }
[ $# = 0 ] || { sed -n '2,/^set/{/^#/s/^# \?//p}' "$0" >&2; exit 2; }
cd "$(dirname "$0")"
for tool in flatpak flatpak-builder; do
    command -v $tool >/dev/null || { echo "build.sh: there is no $tool here: install it first" >&2; exit 1; }
done
if [ -n "$pack" ]; then
    last="pack the result into build/horda.flatpak, which takes several minutes and prints nothing"
else
    last="leave the result in build/repo, unpacked"
fi
say() { printf '\n==> %s\n' "$*"; }
id=io.github.mvysny.Horda
flathub=https://dl.flathub.org/repo/flathub.flatpakrepo
engine=io.qt.qtwebengine.BaseApp//$(sed -n "s/^base-version: '\(.*\)'$/\1/p" "flatpak/$id.yml")
# The version, and the commit, with `-dirty` if there are uncommitted changes.
version="$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml) ($(git describe --always --exclude '*' --dirty))"
cat <<EOF
Building Horda $version as a Flatpak. This will:
  1. delete build/
  2. add Flathub to your own Flatpak repositories, if it isn't there
  3. install or update the SDK and the BaseApps from it, some 4 GB the first time
  4. fetch the sources that flatpak/$id.yml names, and build them with this Horda
  5. $last
It uploads nothing.
EOF

say "Deleting build/"
rm -rf build
mkdir build

say "Adding Flathub, if it isn't there"
flatpak remote-add --user --if-not-exists flathub "$flathub"

say "Installing or updating the page engine, Qt WebEngine with Chromium"
# At whatever fixes Flathub has. The manifest's page-engine says why it doesn't come with PySide.
flatpak install --user --noninteractive --or-update flathub "$engine"
LC_ALL=C flatpak info --user "$engine" | grep -E '^ *(Subject|Date|Commit):'
cp -a "$(flatpak info --user --show-location "$engine")/files" build/page-engine

say "Installing or updating the SDK and PySide's BaseApp, and building"
flatpak-builder --user --install-deps-from=flathub --state-dir=.flatpak-builder \
    --disable-rofiles-fuse --subject="Horda $version" --repo=build/repo build/app "flatpak/$id.yml"

rm -rf build/page-engine
if [ -z "$pack" ]; then
    say "Built build/repo, Horda $version"
    echo "Try it: flatpak install --user $PWD/build/repo $id"
    exit
fi

say "Packing it into one file: several minutes, with no output"
# With Flathub's address in it, so that installing it fetches the runtime.
flatpak build-bundle --runtime-repo="$flathub" build/repo build/horda.flatpak "$id" stable

say "Built build/horda.flatpak, Horda $version"
(cd build && sha256sum horda.flatpak)
echo "Try it: flatpak install --user build/horda.flatpak"
