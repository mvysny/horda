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

2. Check that CI is green for that commit: `gh run list --limit 1`.

3. In `pyproject.toml`, change `0.1.dev0` to `0.1`, and commit it. Don't push yet:

   ```
   git commit -am "Horda 0.1"
   ```

4. Build it. The first line has to say `0.1`, and a commit without `-dirty`:

   ```
   ./build.sh
   ```

5. Install it, test it, and then try it yourself: open a project, a terminal and Files. CI did the test
   on Ubuntu, so do this on Fedora, with its kernel and SELinux.

   ```
   flatpak install --user build/horda.flatpak
   python3 -m pytest smoke
   flatpak run io.github.mvysny.Horda
   ```

   If something is wrong, fix it, commit, and go on from step 4.

6. Tag the commit, and publish it with the file:

   ```
   git tag -a 0.1 -m "Horda 0.1"
   git push origin master 0.1
   gh release create 0.1 build/horda.flatpak --verify-tag --title "Horda 0.1" --generate-notes
   ```

7. In `pyproject.toml`, change `0.1` to `0.2.dev0`, commit it and push:

   ```
   git commit -am "On the way to 0.2"
   git push
   ```
