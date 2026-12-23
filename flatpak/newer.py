#!/usr/bin/env python3
"""Says what is newer than in the last release of the Flatpak: Horda, the page engine, and what the
manifest pins. It only looks, and changes nothing. If there is something, raise what is pinned in
io.github.mvysny.Horda.yml, commit and push that, and run `build.sh --newest`, which takes the rest.
Usage: flatpak/newer.py
"""

import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "io.github.mvysny.Horda.yml"
HORDA = "https://github.com/mvysny/horda.git"
BASE_APPS = ("io.qt.PySide.BaseApp", "io.qt.qtwebengine.BaseApp")
"""The one that the bundle is built on, and the one with Chromium that it is built on in turn."""


def git(*args: str) -> str:
    asked = ["git", "-C", str(HERE), *args]
    return subprocess.run(asked, check=True, capture_output=True, text=True).stdout


def refs(url: str, pattern: str) -> list[str]:
    """The names of the repository's tags or branches."""
    lines = git("ls-remote", "--refs", url, pattern).splitlines()
    return [re.sub(r"^\S+\s+refs/(tags|heads)/", "", line) for line in lines]


def ask(url: str) -> object:
    with urllib.request.urlopen(url, timeout=30) as answer:
        return json.load(answer)


def version(text: str) -> tuple[int, ...] | None:
    """Of a release such as `v0.76.0`; None for anything else, such as a release candidate."""
    found = re.fullmatch(r"v?(\d+(?:\.\d+)+)", text)
    return tuple(int(part) for part in found[1].split(".")) if found else None


def newest(names: list[str]) -> str:
    return max((name for name in names if version(name)), key=lambda name: version(name) or ())


def horda(pinned: str) -> list[str]:
    git("fetch", "-q", "origin", "master")
    log = git("log", "--oneline", f"{pinned}..origin/master", "--", ":/horda", ":/bin").splitlines()
    return [f"Horda: {len(log)} commits since {pinned[:7]}"] if log else []


def page_engine(branch: str, released: str | None) -> list[str]:
    """What Flathub changed in the BaseApps since the last release, whose build took what there was.
    Chromium's comes to Horda only once PySide's was built anew on it, with a commit of its own."""
    found = []
    for app in BASE_APPS:
        url = f"https://github.com/flathub/{app}.git"
        there = newest(
            [name.removeprefix("branch/") for name in refs(url, "refs/heads/branch/6.*")]
        )
        if (version(there) or ()) > (version(branch) or ()):
            found.append(f"{app}: there is a branch {there}, and the manifest is on {branch}")
        if released is None:
            continue
        query = urllib.parse.urlencode(
            {"sha": f"branch/{branch}", "since": f"{released}T00:00:00Z"}
        )
        commits = ask(f"https://api.github.com/repos/flathub/{app}/commits?{query}")
        assert isinstance(commits, list)
        if commits:
            last = commits[0]["commit"]["committer"]["date"][:10]
            found.append(f"{app}: {len(commits)} commits since {released}, the last on {last}")
    return found


def pinned_source(source: dict[str, str]) -> list[str]:
    url = source.get("url", "")
    if "tag" in source:
        there = newest(refs(url, "refs/tags/*"))
        name = url.removesuffix(".git").rsplit("/", 1)[1]
        if (version(there) or ()) <= (version(source["tag"]) or ()):
            return []
        commit = git("ls-remote", url, f"refs/tags/{there}^{{}}", f"refs/tags/{there}").split()
        # An annotated tag names its commit in a line of its own, with ^{}, after the tag's.
        said = [f"{name}: {there}, and the manifest has {source['tag']}", f"  commit: {commit[-2]}"]
        if name == "fzf":
            said.append("  and fzf-modules.json has to follow its go.mod")
        return said
    if "files.pythonhosted.org" not in url:
        return []
    file = re.fullmatch(r"(.+)-([^-]+)\.tar\.gz", url.rsplit("/", 1)[1])
    assert file is not None, url
    found = ask(f"https://pypi.org/pypi/{file[1]}/json")
    assert isinstance(found, dict)
    there = found["info"]["version"]
    if there == file[2]:
        return []
    archive = next(each for each in found["urls"] if each["packagetype"] == "sdist")
    return [
        f"{file[1]}: {there}, and the manifest has {file[2]}",
        f"  url: {archive['url']}",
        f"  sha256: {archive['digests']['sha256']}",
    ]


def main() -> int:
    if len(sys.argv) > 1:
        print(__doc__, file=sys.stderr)
        return 2
    manifest = yaml.safe_load(MANIFEST.read_text())
    sources = [
        source
        for module in manifest["modules"]
        for source in module["sources"]
        if isinstance(source, dict)
    ]
    days = sorted(tag.removeprefix("flatpak-") for tag in refs(HORDA, "refs/tags/flatpak-*"))
    released = days[-1] if days else None
    if released is None:
        print("There is no release yet, so whatever Flathub has now will be new.")
    else:
        ago = (date.today() - date.fromisoformat(released)).days
        print(f"The last release is of {released}, {ago} days ago.")
    pinned = next(source["commit"] for source in sources if source.get("url") == HORDA)
    found = horda(pinned) + page_engine(str(manifest["base-version"]), released)
    for source in sources:
        found += pinned_source(source)
    print("\n".join(found) if found else "Nothing is newer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
