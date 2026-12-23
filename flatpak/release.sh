#!/bin/bash
# Makes a release of the Flatpak: names master's newest commit in the manifest, commits that, and
# builds it into FOLDER. It publishes nothing, but says what would. To be run every few weeks also
# with no change of Horda's: only a new build has Chromium's newer fixes.
# Usage: flatpak/release.sh FOLDER
set -euo pipefail
[ $# = 1 ] || { sed -n '2,/^set/{/^#/s/^# \?//p}' "$0" >&2; exit 2; }
folder=$(realpath -m "$1")
cd "$(dirname "$0")/.."
manifest=flatpak/io.github.mvysny.Horda.yml
fail() { echo "release.sh: $*" >&2; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || fail "commit or undo your changes first"
git fetch -q origin master
commit=$(git rev-parse HEAD)
[ "$commit" = "$(git rev-parse origin/master)" ] || fail "push first: the manifest names what GitHub has"
sed -i "/url: .*mvysny\/horda\.git/{n;s|commit: .*|commit: $commit|}" "$manifest"
flatpak/build.sh "$folder"
git diff --quiet || git commit -q -m "The Flatpak is Horda at ${commit:0:7}" "$manifest"
tag=flatpak-$(date +%Y-%m-%d)
cat <<EOF

Built. Try it: flatpak install --user $folder/horda.flatpak
Then publish it:
  git push
  gh release create $tag $folder/horda.flatpak --title "Horda as a Flatpak, $(date +%Y-%m-%d)" \\
      --notes "Horda at $commit. SHA-256: $(sha256sum "$folder/horda.flatpak" | cut -d' ' -f1)"
EOF
