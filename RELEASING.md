# Releasing Horda

A release is a tag in git and `horda.flatpak` on GitHub's page for it. Every two weeks, look whether
one is due; sooner if a hole in Chromium is being used and Flathub has the fix.

You need `flatpak`, `flatpak-builder` and `gh`, logged in, on a Linux with some 10 GB free.

## Is one due?

1. Run `flatpak/newer.py`. It says what is newer than in the last release, and changes nothing. If
   nothing is, you are done.
2. Raise what it says is outdated in `flatpak/io.github.mvysny.Horda.yml`: it prints the commit, or
   the address and the hash, to put there. With a newer fzf, `flatpak/fzf-modules.json` has to follow
   fzf's `go.mod`.
3. Commit and push that.

New versions of Flathub's BaseApps, which bring Qt and Chromium, need no change here: the build
takes the newest. A newer *branch* of theirs does: raise `base-version` and `runtime-version` together.

## Make it

`pyproject.toml` holds the version: between releases the one to come, with `.dev0`, as Python writes
what Gradle calls `-SNAPSHOT`. Here, `0.1` is released and `0.2` is next.

1. Check that the checkout is clean, and is what GitHub has. This has to end with one line, with no
   `ahead` or `behind` in it, and no files under it:

   ```
   git switch master && git pull && git status -sb
   ```

2. Check that CI is green for that commit. No line means that it hasn't started:

   ```
   gh run list --commit $(git rev-parse HEAD)
   ```

3. In `pyproject.toml`, change `0.1.dev0` to `0.1`, and commit it. Don't push yet:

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
   python3 -m pytest smoke
   flatpak run io.github.mvysny.Horda
   ```

   If something is wrong, fix it, commit and push, so that CI tests the fix. Then go on from step 2,
   without step 3, which is done.

6. Tag the commit that `build.sh` named, here `1a2b3c4`, as master may have moved on since. Publish it
   with the file. `--atomic` pushes no tag if GitHub refuses master:

   ```
   git tag -a 0.1 -m "Horda 0.1" 1a2b3c4
   git push --atomic origin master 0.1
   gh release create 0.1 build/horda.flatpak --verify-tag --title "Horda 0.1" --generate-notes \
       --notes "What is new, and whether Chromium's fixes are."
   ```

   Write the notes yourself: GitHub adds only the pull requests, and neither what went straight to
   master nor a newer Chromium is one.

   From then on GitHub lets nobody change the file or the tag, you included, as the repository has
   immutable releases on (`D_release_trust`). Something wrong with it is fixed by the next version.
   Check that the setting is still on, and that GitHub vouches for the file:

   ```
   gh api repos/mvysny/horda/immutable-releases
   gh release verify-asset 0.1 build/horda.flatpak
   ```

7. In `pyproject.toml`, change `0.1` to `0.2.dev0`, commit it and push:

   ```
   git commit -am "On the way to 0.2"
   git push
   ```
