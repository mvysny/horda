# CI tests the Flatpak that users run, not two distributions' packages

CI ran the gate twice from a checkout, in a container of Fedora 45 and in one of Ubuntu 26.04, each
with its own packages. Horda is installed as a Flatpak, which has other ones, and no job ran those:

| | Python | PySide and Qt | Who has it |
|---|---|---|---|
| The Flatpak | 3.13 | 6.11.3 | every user |
| Fedora 45 | 3.15 | 6.12.1 | the developers, CI |
| Ubuntu 26.04 | not looked up | 6.10 | CI |

So a call that came with Qt 6.12, or with Python 3.14, passes on Fedora and breaks at the user.

**It works (2026-12-25):** on the branch `worktree-ci-on-flatpak`, the job `check-flatpak` builds the
Flatpak on GitHub, installs it, tests the package from outside and runs all of `tests/` but one file on
its libraries. How, and what differs there, is in `design/testing.md`, "The Flatpak".

## For the owner to decide

- `Q_ubuntu_job`: does `check-ubuntu` go now? Proposed: yes. The Flatpak's job has an older Qt than
  Fedora's too, the one that users have, and is a real Ubuntu, with its kernel and AppArmor, where a
  container has the runner's. What would go with it: Qt 6.10, Python and qtermwidget as Ubuntu packages
  them, which only a developer on Ubuntu has. That is `Q_ubuntu` in `drop-hordas-own-terminal.md`. Until
  then CI has three jobs, side by side, so it takes no longer.
- `Q_when`: on every push to master and every pull request, as the job is now? Proposed: yes, as it
  takes as long as the other two.
- `Q_flake`: what failed in this job, now and then, waited for the keyboard after a menu, every time that
  was looked into: "Not solved" in `design/testing.md`. With two parts, that was 1 run in 6. The other
  jobs have such flakes too: 16 of the last 59 runs of CI failed, for any reason. Worth a look of its
  own, as a user may meet it as well.

## What the trial found

**The runner** (was `Q_runner`): `ubuntu-latest` is Ubuntu 26.04, and builds and runs Flatpaks as it
is, with no root and no setting, as Ubuntu has AppArmor profiles for bwrap and Flatpak. A container of
Fedora's runs them too with `--privileged`, but then the kernel is still the runner's, so there is
nothing to gain.

**The time** (was `Q_when`), of a job that takes some 10 minutes, no more than the other two:

| | |
|---|---|
| Ubuntu's packages | 0:15 to 0:25 |
| The SDK and the BaseApps, 5.8 GB on the disk | 1:10 to 1:25 |
| The build | 2 to 3 minutes; with the cache, both together 2:00 to 2:55 |
| Installing it | 0:01 |
| The smoke tests | 0:20 |
| The tests on its libraries, in two parts | 5:30 to 7:05 |

- **Packing the one file took 5 minutes more,** so CI doesn't: `./build.sh --unpacked`, and Flatpak
  installs from `build/repo`. That one file is thus tested only at a release, in step 5.
- **GitHub's cache keeps 10 GB for a repository.** What was compiled is 410 MB of it and saves some two
  minutes. The SDK comes as fast from Flathub.

**The suite doesn't wait for much** (was `Q_libraries_alone`): with the build at two to three minutes,
keeping an earlier one is not worth a second way to do it. For a developer it is so already:
`tests/in-flatpak` takes the Flatpak that is installed, with the checkout's `horda/`.

**Locally too** (was `Q_local`): `python3 -m pytest smoke` and `tests/in-flatpak`, on Fedora and on
Ubuntu, with no SDK, only the installed Flatpak. All of the latter took 4:33 on 6 cores.

**The failures of the first trial, 78 and 52 errors, were none of Horda's.** That one used `flatpak
build`; `flatpak run --usr-path` with the missing programs added to a `/usr` like the runtime's left 8:

- git had no `git-upload-pack`, 1; `/sys` is no sysfs there, 2, now `/sys/devices` in the test.
- Horda knew that it was in a Flatpak, 3, in tests of what it does outside one.
- The menu under its tab, 2: Horda asks for the right place, and with Qt 6.11.3 it comes a pixel further
  to the right. The test allows it now.
- The fonts and the tabs' icons that failed in the first trial didn't in this one.

## Rejected

- **The checkout on Fedora and only the smoke tests on the Flatpak:** cheaper, but a call that is
  missing in 6.11 shows only where one of the few tests goes.
- **Only the Flatpak, no checkout:** the developers run the checkout, and mypy and ruff aren't in the
  Flatpak.
- **The suite on the Flatpak in both distributions:** every library of Horda's is in the Flatpak, so it
  would run some 900 tests twice for another mutter and tmux.
- **The smoke tests in two VMs before a release:** CI's runner is a real Ubuntu, and the release is made
  on Fedora, with SELinux enforcing, where step 5 of `RELEASING.md` runs them.

## Left to do

- What the owner decides above; then the lasting part of "For the owner to decide" and "Rejected" goes
  to `design/decisions.md`, and this file goes.
