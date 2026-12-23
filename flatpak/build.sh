#!/bin/bash
# Builds Horda's Flatpak into one file, FOLDER/horda.flatpak, with whatever else the build leaves
# there. It needs flatpak and flatpak-builder, and fetches the SDK, some 4 GB, from Flathub, for this
# user alone; best in a VM, such as `tests/vms/vms`' Ubuntu. It uploads nothing.
# Usage: flatpak/build.sh [--newest | --checkout] FOLDER
#              Horda as the manifest names it
#   --newest   for a release: master's newest commit, which the manifest then names, in a commit of its
#              own; says at the end how to publish. Every few weeks, also with no change of Horda's, as
#              only a new build has Chromium's newer fixes: newer.py says what is new
#   --checkout Horda as this checkout has it committed, and the manifest stays as it is
set -euo pipefail
id=io.github.mvysny.Horda
here=$(cd "$(dirname "$0")" && pwd)
manifest=$here/$id.yml
which=manifest
case "${1-}" in --newest|--checkout) which=${1#--}; shift ;; esac
[[ $# = 1 && "$1" != -* ]] || { sed -n '2,/^set/{/^#/s/^# \?//p}' "$0" >&2; exit 2; }
fail() { echo "build.sh: $*" >&2; exit 1; }
name_horda() {  # in the manifest $1, the repository $2 and the commit $3
    sed -i "/url: .*mvysny\/horda\.git/{s|url: .*|url: $2|;n;s|commit: .*|commit: $3|}" "$1"
}

commit=$(git -C "$here" rev-parse HEAD)
if [ $which = newest ]; then
    [ -z "$(git -C "$here" status --porcelain --untracked-files=no)" ] || fail "commit or undo your changes first"
    git -C "$here" fetch -q origin master
    [ "$commit" = "$(git -C "$here" rev-parse origin/master)" ] ||
        fail "this checkout isn't at GitHub's master, which is what the manifest names: push or pull first"
fi

mkdir -p "$1"
cd "$1"
cp "$manifest" "$here/fzf-modules.json" .
case $which in
    checkout) name_horda "$id.yml" "file://$(git -C "$here" rev-parse --show-toplevel)" "$commit" ;;
    newest) name_horda "$id.yml" https://github.com/mvysny/horda.git "$commit" ;;
esac
flathub=https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak remote-add --user --if-not-exists flathub "$flathub"
# Which also updates them: the page engine comes from Flathub's BaseApp, at whatever fixes it has.
flatpak-builder --user --install-deps-from=flathub --force-clean --disable-rofiles-fuse \
    ${HORDA_FLATPAK_KEY:+--gpg-sign="$HORDA_FLATPAK_KEY"} --repo=repo build "$id.yml"
# With Flathub's address in it, so that installing it fetches the runtime.
flatpak build-bundle --runtime-repo="$flathub" repo horda.flatpak "$id" stable
sum=$(sha256sum horda.flatpak | cut -d' ' -f1)
echo "Built $PWD/horda.flatpak, SHA-256 $sum"
[ $which = newest ] || exit 0

cp "$id.yml" "$manifest"  # only now: a build that fails leaves the checkout as it was
git -C "$here" commit -q -m "The Flatpak is Horda at ${commit:0:7}" -- "$manifest"
day=$(date +%Y-%m-%d)
cat <<EOF

Try it:
  flatpak install --user $PWD/horda.flatpak
Then publish it, from the checkout:
  git push
  gh release create flatpak-$day $PWD/horda.flatpak --title "Horda as a Flatpak, $day" \\
      --notes "Horda at $commit. SHA-256: $sum"
EOF
