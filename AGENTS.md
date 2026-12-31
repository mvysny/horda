# Horda — AGENTS.md

## What this is

Horda is for programming in safe environments, above all with AI coding agents: code, build tools
and agents stay inside virtual machines, so a rogue build script or a misled agent can't reach
anything else. It opens your projects as tabs of one window, whichever VM they live in. A
tab shows a VM's code-server, a terminal or the VM's files, and every connection into a VM is ssh.
Horda owns the window, the list of projects and the connections; ssh, code-server and tmux do the
rest.

## Promises

- **The client machine stays out of reach.** Nothing a VM sends can run code on it through Horda.
- **What programming needs, by the simplest means.** The work is done by programs in the VM, which a tab shows and Horda never looks inside: code-server, Claude Code, lazygit. Horda builds only what they can't do: what spans VMs or the client machine, such as the search and Files, and what its tabs stand on, such as a project's worktrees. See `D_purpose`.
- **Nothing of Horda's is installed in a VM.** No daemon and no helper, only ssh and the tools the user put there.
- **It doesn't manage VMs.** The user creates them; Horda starts them and shuts them down, and doesn't copy, migrate or cluster them.
- **Reviewable before it runs.** Horda is Python, installed as its source, and an update is a diff that the user, or the user's agent, can read first, at any size of Horda. A build is fine where it names its sources by hash, as a Flatpak's does. Features come before smallness: `D_reviewable`.

## Design docs

| File | Owns | Loaded |
|---|---|---|
| `README.md` | the pitch, why there is a Horda, the commands that install it; the rest is a link into `docs/` | — |
| `docs/` | the manual, https://horda-ai.de/, Horda's public face: its home page leads to the Gateway's and horda-herdr's own manuals. A page per subject: installing and updating the Flatpak, what hosts and VMs need, how to use Horda, its keys, other tools' bugs, how Horda differs from the tools nearest to it. It says what is in master; what isn't released yet, with its version | lazy |
| `DEVELOPING.md` | running Horda from its checkout: its packages, how old its Chromium is; the tests, building the Flatpak | — |
| `AGENTS.md` (this) | promises, invariants, the module map, conventions, commands | every turn |
| `RELEASING.md` | the steps of a release, by hand | — |
| `CHANGELOG.md` | what each release brings to its users; a release's part of it is its notes on GitHub | — |
| `design/decisions.md` | why this and not that — `D_` entries, FAQ-shaped | lazy |
| `design/research.md` | what Qt WebEngine, qtermwidget, ssh, virsh and fzf actually do, and the tools nearest to Horda — `R_` entries, each claim with provenance | lazy |
| `design/upstream-bugs.md` | bugs of Qt, PySide and the like that we found and no release has fixed yet — `U_` entries: what to report where or to wait for, what Horda does meanwhile, and what goes once it is fixed | lazy |
| `design/testing.md` | running the gate and the tests away from CI's Fedora, what their surroundings lack that a desktop has, pictures and mockups of the window, the host with VMs of its own | lazy |
| `design/ideas/` | what comes next, one file per idea, deleted on graduation | transient |
| `tests/gateway/docs/`, `tests/gateway/design/` | the Gateway's own: its manual, https://mvysny.github.io/horda-gateway/, with what a host needs, its setup and who has access; the protocol, what goes on at the host and why. Not told again here | lazy |
| doc comments | what one symbol does and why it is shaped so | at the symbol |

Every fact lives in exactly one of these; the others link to it.

## Invariants

- **Whatever comes from a VM is untrusted.** It is shown as plain text, never as markup, and never becomes part of a command but as base64 (`D_terminal_folder`) or as a port number checked to be one, for an app's page (`D_app_ports`); a file's name goes on stdin or over SFTP (`D_files_tab`). A tooltip is markup to Qt as soon as it looks like some: it goes through `rows.tooltip`.
- **Commands name a host only as `hosts.at` accepted it, a VM only by its UUID, and a session only by Horda's own name or by its keeper's id, tmux's `$3` or herdr-core's `t7`.** Any other name would need quoting for a shell that may be bash or fish.
- **Horda reaches a host only through its Gateway,** as the user `horda`, with Horda's own key, and only if the host has the key that the user accepted; neither `~/.ssh` nor ssh's agent is read. The client machine is a host as any other, `localhost`. A VM's key is never checked: the Gateway refuses a VM that another could pose as, unless its host's admin allows that. See `D_vm_keys`.
- **Nothing waits on the main loop,** Qt's. A VM that is off takes seconds to fail; run programs through `process.ask`, which answers later. Only what Files does waits, on a thread of its tab's own (`horda.worker`, `D_files_tab`).
- **Qt WebEngine is loaded before the QApplication is made:** importing `horda.ui` loads it.
- **No application-wide event filter in Python:** PySide crashes on Qt WebEngine's own objects. A window's keys are taken at its `QWindow`, see `horda.ui.watch` (`R_qt_webengine`).

## Module map

- `bin/` — `horda` starts the app from its checkout.
- `horda/` — what needs no window: the hosts and their VMs, the folders in a VM, the way to its code-server, to its Orca, with the link that pairs its page (`horda/orca.py`), and to its apps, which the normal browser opens, each at a port of its own, what the first two share, a server at a port here (`horda/server.py`), what a terminal shows that a click opens, the paths of files among it (`horda/links.py`), opening such a file in the project's window of code-server (`horda/opening.py`), a program in a pty, and what Horda reads out of what it prints, such as what it says it does (`horda/terminal.py`), the tmux session that a terminal shows, a shell's, lazygit's or Claude Code's, and the only keys tmux takes there (`horda/shell.py`, `horda/tmux.conf`), the same in herdr-core (`horda/herdr.py`), which of the two keeps the terminals (`horda/keeper.py`, `D_herdr_core`), a project's git worktrees (`horda/worktrees.py`), where a VM keeps the user's skills for its agents (`horda/skills.py`), the way into a VM, through its host's Gateway (`horda/way.py`), the program that listens here for a port in a VM (`horda/listen.py`), a host's reports through the connection that all others to it go through (`horda/host_watch.py`), the Gateway on a host as Horda sees it, with Horda's own key and the hosts' keys that the user accepted (`horda/gateway.py`), waking from a suspend, running programs here and over ssh, D-Bus on Qt's loop (`horda/dbus.py`), the saved state, whether Chromium draws the pages with the GPU, whether a page's process has Chromium's whole sandbox (`horda/sandbox.py`), whether Horda runs in a Flatpak and what that hides of the client machine (`horda/flatpak.py`), which Horda it is, by its commit (`horda/about.py`), whether a newer one is out (`horda/releases.py`, `D_release_check`), Horda's own keys (`horda/tab_keys.py`), each VM's colour, the terminals' themes (alacritty-theme's files, copied into `horda/alacritty-themes/`) and font, the folders opened last, what a project opens with (`horda/first_tab.py`), the groups that the tabs come in, their order and their two letters in the strip (`horda/tab_groups.py`), the desktop entry that gives GNOME Horda's icon, one Horda for each user, a bell's desktop notification (`horda/notices.py`), and for Files, the client machine's files (`horda/files.py`), a VM's over SFTP (`horda/sftp.py`), and copying between them (`horda/copying.py`).
- `horda/ui/` — the window, its tabs in their groups, as a tree at the left or collapsed to a strip (`horda/ui/tab_tree.py`, `D_tab_tree`), Alt+T's menu and the preferences, in PySide6; each code tab and Orca's a `QWebEngineView`, in what both share (`horda/ui/server_page.py`), each terminal a `QTermView` that qtermwidget draws, reached through ctypes (`horda/ui/qtermwidget.py`), its block characters from a font that Horda makes (`horda/ui/block_font.py`); over it, the popup that spells out the address of a link that a program set (`horda/ui/link_popup.py`); the dialogs that open, make and delete a worktree (`horda/ui/worktree_dialogs.py`), the one that adds a host (`horda/ui/add_host.py`), and About (`horda/ui/about.py`); and Files, two panes (`horda/ui/files_pane.py`) in a tab (`horda/ui/files_tab.py`), with what it asks over them (`horda/ui/cover.py`).
- `tests/gateway/` — the Gateway, a script that is all that Horda reaches on a host: a repository of its own, mvysny/horda-gateway, as a git submodule at the commit that Horda's tests run against. What Horda may ask and what it hears is in `tests/gateway/design/protocol.md`. Never change it from here: a change is made and read there, then the submodule moves on.
- `flatpak/` — Horda as a Flatpak, which is how it is installed (`D_flatpak`): the manifest, every source but Horda's own by its hash, `version.sh`, which says which Horda the checkout is, and `newer.py`, which says what is newer than in the last release. `build.sh` in the root builds it.
- `tests/` — `check` is the gate, and `testbed` runs the app without a screen, for trying Horda by hand.
- `tests/python/` — Horda's tests, pytest.
- `tests/support/` — what the tests, `testbed` and `tests/smoke` stand on: `desktop.py` is the headless compositor, `hosts.py` and `bin/` turn folders into hosts and VMs, each VM with a tmux and a herdr-core of its own and each host with a dummy Gateway, or the real one for a few tests, `sshd.py` puts the real ssh in between, `gateways.py` the real Gateway, `code_server.py` is what listens in a VM, with the sockets that take a file to open, `orca.py` is a VM's Orca, `notifications.py` is GNOME Shell's notification server.
- `tests/smoke/` — pytest too, but of the installed Flatpak, from outside its window; not part of `check`.

## Conventions

- **Python 3.11+, Qt 6 through PySide6 with Qt WebEngine for the window and the rest (`D_qt_webengine`, `D_qt_not_glib`), jeepney for D-Bus, qtermwidget for the terminals, all from Fedora's packages.** Nothing from PyPI, so no venv and no lock file; a package Fedora doesn't have waits on the owner.
- **Linux everywhere:** the client machine, the hosts and the VMs have GNU tools and `/proc`. Nothing is done for a Mac (`D_linux_alone`) or for Windows.
- **Type hints everywhere in `horda/`, checked by `mypy --strict`.** PySide6 ships its own stubs; jeepney has none.
- **Commit to master whenever a piece of work is done, without asking; push only when asked.** A bigger rework goes on a worktree branch and a PR, when the owner says so.
- **What a user will notice gets its line in `CHANGELOG.md`, in the same commit,** under the version to come: one unwrapped line in the user's words, with whole addresses for links, as GitHub's release notes keep every line break and resolve no relative link.
- **Tests drive the real window with real keys;** only the hosts and VMs, and GNOME Shell's notification server, are stand-ins. No mocks.
- **Tests leave the user's own things alone, their tmux and herdr-core above all:** a test's tmux has a `TMUX_TMPDIR` that exists, see `design/testing.md`.
- **What touches a terminal is tried on both keepers:** the tests on the real herdr-core run in CI, and here only in a VM (`design/testing.md`, "herdr-core").
- **`@dataclass(frozen=True)` for data,** plain functions where no state is kept.
- **The words:** a *host* is a machine that runs VMs, at first mention a *VM host*; the *client machine* is the computer that Horda runs on, always in full, and may be a host too, `localhost`; *Client*, alone, is a program that asks a Gateway, such as Horda. Never "box", and in docs and comments never "your computer", which could be either machine; only the window says "this computer".
- **Docs and examples use invented names,** the VMs `web` and `phone` on the host `tower`, never anybody's own setup.
- **Errors are loud, and shown where the user looks:** in the window, saying which host or VM.

## Commands

- `git submodule update --init` — once in each new checkout and worktree: the tests need `tests/gateway/`.
- `tests/check` — the gate: pytest, mypy, ruff, the doc tripwires; natively on Fedora Workstation 45+, fully updated, and nowhere else (`D_fedora_alone`); CI runs it on Fedora, and on Ubuntu the two of the next line (`.github/workflows/ci.yml`, `design/testing.md`).
- `python3 -m pytest tests/smoke`, `tests/in-flatpak` — the installed Flatpak from outside, and the tests on its libraries, which are older than Fedora's (`design/testing.md`, "The Flatpak").
- `tests/in-container` — the gate in a container with CI's packages, in parts side by side; `--cpus 0.7 --times 5 tests/python/test_window.py -k typing` for a flake.
- `python3 -m pytest tests/python/test_window.py -k typing` — only the tests whose name matches.
- `tests/testbed type=shop wait="web on tower" shot=/tmp/found.png` — the app on this computer's own folders and code-server, over the real ssh, with pictures of it; `--help` has the steps.
- Real VMs, Fedora or Ubuntu, come from `vm.sh` of the `libvirt-vms` skill, which is not in this repository: one for each session and task. The skill's `host.sh create NAME` makes one that is a host with two VMs of its own inside (`design/testing.md`).
- `ruff format . bin/horda tests/testbed` — format the code.
- `bin/horda` — run it; needs a display.
- `./build.sh` — `build/horda.flatpak` from the checkout as it is, with the version of `pyproject.toml`; `--unpacked` stops before that file, minutes earlier; needs flatpak-builder, so in a VM of `vm.sh`'s.

## Skills this project follows

- **Component-oriented:** self-sufficient widgets that fetch their own data, no MVC layers, and nothing outside `horda/ui/` knows a widget; the `cop` skill has the rules.
- **An idea is one file under `design/ideas/`,** deleted once its lasting facts are in the table above; the `ideas-folder` skill.

## Maintenance of this file

Loaded every turn; cap 34 KB. Over it, in this order:
delete what has no home — status, history, class lists, what the code already says; trim
each line to its fact plus one clause and send the explanation home — why →
`design/decisions.md`, how in one symbol → its doc comment, what upstream does →
`design/research.md`; only then a module's own `AGENTS.md`, peripheral modules first, never the
core. Never paraphrase a lazy entry into a line here. `design/verify_design_tripwires.sh` checks
the cap and the cites.
