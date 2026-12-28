#!/bin/bash
# Prints which Horda this checkout is, as in `0.2.dev0 (1a2b3c4, 2026-12-28)`: the version, the commit,
# with `-dirty` if there are uncommitted changes, and the commit's day. build.sh puts it into the
# Flatpak, which has no git; Horda asks for it as it starts from its checkout (horda/about.py).
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml)
commit=$(git describe --always --exclude '*' --dirty)
day=$(git log -1 --format=%cs)
echo "$version ($commit, $day)"
