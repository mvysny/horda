# Releasing Horda

A release is a tag in git and `horda.flatpak` on GitHub's page for it. Every two weeks, look whether
one is due; sooner if a hole in Chromium is being used and Flathub has the fix.

You need `flatpak`, `flatpak-builder` and `gh`, logged in, on a Linux with some 10 GB free.

## Is one due?

1. Run `flatpak/newer.py`. It says what is newer than in the last release, and changes nothing. If
   nothing is, you are done.
2. Raise what it says is outdated in `flatpak/io.github.mvysny.Horda.yml`: it prints the commit, or
   the address and the hash, to put there. With a newer fzf, raise `main.version` in its build command
   too, and `flatpak/fzf-modules.json` has to follow fzf's `go.mod`.
3. Commit and push that.

New versions of Flathub's BaseApps, which bring Qt and Chromium, need no change here: the build
takes the newest. A newer *branch* of theirs does: raise `base-version` and `runtime-version` together.

## Make it

`pyproject.toml` holds the version: between releases the one to come, with `.dev0`, as Python writes
what Gradle calls `-SNAPSHOT`. Here, `0.1` is released and `0.2` is next.

A version is `major.minor`, or `major.minor.bugfix`, numbers alone: `0.3`, never `v0.3` or `0.3.0`. The
tag is the same, as Horda reads it to tell whether a newer one is out (`D_release_check`), and
`horda.releases.order` says which comes first.

- **minor** goes up with a release that brings something new: `0.3`, and after `0.9` comes `0.10`.
- **bugfix** goes up with one that only fixes, Chromium's fixes too: `0.3.1`. Put it in place of the
  `0.4.dev0` that master has by then; after the release, master is on the way to `0.4.dev0` again. A
  build of one's own that says `0.4.dev0` isn't told of `0.3.1`.
- **major** goes up when the owner says so.

1. Check that the checkout is clean, and is what GitHub has. This has to end with one line, with no
   `ahead` or `behind` in it, and no files under it:

   ```
   git switch master && git pull && git status -sb
   ```

2. Check that CI is green for that commit. No line means that it hasn't started:

   ```
   gh run list --commit $(git rev-parse HEAD)
   ```

3. In `CHANGELOG.md`, look through the part of this release: `git log` since the last tag shows
   whether something is missing. Put today in place of `not released yet`, and add up to which day it
   has Chromium's fixes, the `Date` that this prints:

   ```
   flatpak remote-info --user flathub io.qt.qtwebengine.BaseApp//6.11
   ```

   In `pyproject.toml`, change `0.1.dev0` to `0.1`, and commit both. Don't push yet:

   ```
   git commit -am "Horda 0.1"
   ```

4. Build it. The first line has to say `0.1`, and a commit without `-dirty`, which step 6 needs:

   ```
   ./build.sh
   ```

5. Install it, test it, and then try it yourself: open a project, a terminal and Files. CI did the test
   on Ubuntu, so do this on Fedora, with its kernel and SELinux. Quit your own Horda first: while it
   runs, the last line only shows its window, and you would try the old one.

   ```
   flatpak install --user build/horda.flatpak
   python3 -m pytest tests/smoke
   flatpak run io.github.mvysny.Horda
   ```

   If something is wrong, fix it, commit and push, so that CI tests the fix. Then go on from step 2,
   without step 3, which is done.

6. Tag the commit that `build.sh` named, here `1a2b3c4`, as master may have moved on since. Publish it
   with the file, and with that commit's part of `CHANGELOG.md` as the notes; read them before the
   last line. `--atomic` pushes no tag if GitHub refuses master:

   ```
   git tag -a 0.1 -m "Horda 0.1" 1a2b3c4
   git push --atomic origin master 0.1
   git show 0.1:CHANGELOG.md | awk '/^## /{on = $2 == "0.1"; next} on' >build/notes.md
   cat build/notes.md
   gh release create 0.1 build/horda.flatpak --verify-tag --title "Horda 0.1" --notes-file build/notes.md
   ```

   Not `--generate-notes`: GitHub lists only the pull requests, and most of Horda goes straight to
   master.

   From then on GitHub lets nobody change the file or the tag, you included, as the repository has
   immutable releases on (`D_release_trust`). Something wrong with it is fixed by the next version.
   Check that the setting is still on, and that GitHub vouches for the file:

   ```
   gh api repos/mvysny/horda/immutable-releases
   gh release verify-asset 0.1 build/horda.flatpak
   ```

7. In `pyproject.toml`, change `0.1` to `0.2.dev0`. In `CHANGELOG.md`, start `## 0.2 (not released yet)`
   above the last release. In `docs/install.md`, put how big the download is now. Commit and push:

   ```
   git commit -am "On the way to 0.2"
   git push
   ```
