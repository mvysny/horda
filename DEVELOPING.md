# Developing Horda

To use Horda, install the Flatpak, as [its manual](https://mvysny.github.io/horda/install/) says. This is about working on
Horda itself: running it from its checkout, testing it and building the Flatpak. Do that in a VM, as
with any other project.

## Packages

Fedora Workstation 45 or later, or Ubuntu 26.04; everything comes from the distribution's own
packages. The first line is what Horda needs to run, the second what its tests need on top. On
Fedora:

```
sudo dnf install python3-pyside6 qt6-qtwayland python3-pyyaml python3-jeepney qtermwidget openssh-clients fzf
sudo dnf install python3-pytest python3-mypy ruff python3-gobject mutter dbus-daemon openssh-server tmux fish curl
```

On Ubuntu:

```
sudo apt install python3-pyside6.qtwebenginewidgets qt6-wayland qt6-svg-plugins python3-yaml python3-jeepney libqtermwidget6-2 openssh-client fzf
sudo apt install python3-pytest mypy python3-gi mutter dbus-daemon openssh-server tmux fish curl
```

## Test

The first line once in each checkout, as some tests run the real Gateway:

```
git submodule update --init
tests/check
```

`tests/check` runs the tests, the type checker, the linter and the doc checks; CI runs the same, on
Fedora. Ubuntu has no ruff, so there it skips the linter. The tests need no VM, no `virsh` and no
screen: they open the real window on a headless GNOME compositor and press real keys. Some log in with the real ssh, to an sshd that they start for themselves, with
keys of its own; it listens on this computer only. They leave your own tmux alone: their servers
have folders of their own.

To see Horda at work on a computer without a screen, such as a VM:

```
tests/testbed type=shop wait="web on tower" press=Enter wait=Outline shot=/tmp/editor.png
```

It takes this computer for the VM `web`, with your own folders and the code-server that runs here,
and saves a picture. `tests/testbed --help` has the other steps.

## Run it from the checkout

```
bin/horda
```

On a computer whose files matter, know what you give up against the Flatpak: a page that breaks out of
Chromium's sandbox has all of your files within reach, and not `~/Downloads` alone.

**On Ubuntu, make an AppArmor profile first.** Ubuntu refuses a program the user namespaces that
Chromium's sandbox is made of, unless a profile lets it, and without them a page that the VM wrote sees
your files and your network as Horda does, should it get past the rest. From the checkout:

```
sudo tee /etc/apparmor.d/horda >/dev/null <<EOF
abi <abi/4.0>,
include <tunables/global>
profile horda "$PWD/bin/horda" flags=(unconfined) {
  userns,
}
EOF
sudo apparmor_parser -r /etc/apparmor.d/horda
```

The profile confines nothing; it only lets the checkout's `bin/horda` make the namespaces, as
Ubuntu's own profile does for Chrome. It holds only when Horda starts as `bin/horda` or from GNOME,
not as `python3 bin/horda`.

**Chromium is the distribution's here.** Fedora brings its security fixes, in 2026 one to four and a
half months after Chrome. Ubuntu doesn't: its Qt WebEngine is in `universe`, and 26.04's hasn't
changed since February, so it has none of Chrome's fixes since 2026-01-20. A newer Ubuntu comes with a
newer one and then keeps it as it is, and no PPA has a newer one for 26.04. A checkout's Horda runs on
Ubuntu, and its tests pass there, but there the client machine is less out of a VM's reach.

**The desktop entry:** at every start, Horda writes
`~/.local/share/applications/local.Horda.desktop`, through which GNOME shows Horda's icon and has Horda in
its app grid. If you move the checkout, start `bin/horda` from its new place once, and on Ubuntu make
the profile again from there.

**Beside the Flatpak:** the checkout's Horda keeps its state and its key apart, in
`~/.local/state/horda/`, so each host has to be given this key too. GNOME calls both Horda. Don't run
both at once: they take the same port on the client machine for a VM's code-server.

**A line in the terminal that begins with `js:`** is a warning or an error from a code tab's page, as a
browser's console shows them, and not from Horda. This one is nothing to worry about:

```
js: An iframe which has both allow-scripts and allow-same-origin for its sandbox attribute can escape its sandboxing.
```

It is about how code-server shows an extension's panel, such as Claude Code's chat: the panel isn't
closed off from the rest of code-server's page. Both are the same VM's, and the sandbox that keeps
the page away from the client machine is another one, Chromium's own. Horda passes these lines on
just as the page wrote them, so what they say is the VM's word.

## Build the Flatpak

With `flatpak` and `flatpak-builder` installed, and some 10 GB free:

```
./build.sh
flatpak install --user build/horda.flatpak
```

It packs the checkout as it is, uncommitted changes too, and takes the newest Chromium that Flathub
has. To test what you installed, with the packages of the tests from above:

```
python3 -m pytest smoke
tests/in-flatpak
```

The first starts the Flatpak and presses keys in it, in a home folder of its own, so your own Horda is
left alone. The second runs the tests of `tests/` on the Flatpak's Python and Qt, which are older than
Fedora's. CI does both. [RELEASING.md](RELEASING.md) has the steps of a release.

## The manual

`docs/` is <https://mvysny.github.io/horda/>, which `.github/workflows/pages.yml` builds with Jekyll and
publishes at each push to master that changes it. To see it first, at <http://127.0.0.1:4000/horda/>, with
nothing installed but podman:

```
podman run --rm -it -e BUNDLE_FROZEN=true --security-opt label=disable -v "$PWD":/horda:ro -p 127.0.0.1:4000:4000 -w /horda/docs docker.io/library/ruby:3.3 \
    sh -c 'bundle install && bundle exec jekyll serve --host 0.0.0.0 --destination /tmp/site --disable-disk-cache'
```

The manual is of master, so what is in no release yet is marked with the version that brings it.
