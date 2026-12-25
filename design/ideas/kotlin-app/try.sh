#!/bin/bash
# Builds the prototype's image and runs it without a screen: what works is printed, and its window's
# pictures and log go into OUT. The first build compiles QtJambi, about half an hour.
#
# Usage: design/ideas/kotlin-app/try.sh OUT
set -euo pipefail
[ $# = 1 ] || { sed -n 's/^# Usage: /usage: /p' "$0" >&2; exit 2; }
mkdir -p "$1"; out=$(realpath "$1")
cd "$(dirname "$0")"
base=$(podman images --format '{{.Repository}}:{{.Tag}}' --filter reference=localhost/horda-fedora | head -1)
[ -n "$base" ] || { echo "no image to start from: tests/in-container fedora makes it" >&2; exit 1; }
podman build --build-arg BASE="$base" -t localhost/horda-kotlin .
podman run --rm --security-opt label=disable -v "$PWD/../../../tests:/tests:ro" -v "$out:/out" localhost/horda-kotlin
