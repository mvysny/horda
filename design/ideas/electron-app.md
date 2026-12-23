# Horda as an Electron app

Horda rewritten on Electron, in TypeScript, the same program on Linux and macOS. The owner chose
to stay on Python with Qt for now (`waiting/macos-host.md`'s `Q_language`, 2026-12-20), and dropped
the Mac on 2026-12-23 (`D_linux_alone`), which was much of what spoke for Electron. This file holds
the shape that the owner agreed on "if we ever go Electron" (2026-12-20), and what is known
about it.

## Decided (owner, 2026-12-20)

- **TypeScript's types throughout,** as `mypy --strict` checks today. Not plain JavaScript, and
  not Kotlin/JS: Kotlin's declarations wrap the same npm packages and replace none, and its build
  adds packages of its own (below). Whether the source is TypeScript, or JavaScript with JSDoc
  types that `tsc` checks, is `Q_source_form`.
- **Handed out as a git checkout,** for now: no packaging tool, and no signing. Electron comes
  from npm, which marks nothing as downloaded, so Gatekeeper never looks (see the costs).
- **Few npm packages, pinned, and each update a diff that is read.** What runs: `electron`, the
  binary; `@xterm/xterm` with `@xterm/addon-fit` and `@xterm/addon-webgl`; `node-pty`. What builds
  and checks: `typescript`, `@biomejs/biome`, `@playwright/test`. About 40 packages in the lock
  file, most of them native binaries for one platform each. No bundler: Electron loads ES modules
  itself (`Q_esm`).

## The packages

What npm counts for each, with `npm install --dry-run` on 2026-12-20:

| Package | Packages | In Horda as it runs? |
|---|---|---|
| `electron` 45.8.2 | 13 | only the binary it fetches; the rest fetch it, and `@types/node` is types |
| `@xterm/xterm` 6.0.0, `@xterm/addon-fit`, `@xterm/addon-webgl` | 3 | yes; none has a dependency |
| `node-pty` 1.1.0 | 2 | yes; `node-addon-api` only helps compile it |
| `typescript` 7.1.2 | 22 | no: the compiler, ported to Go, a native binary per platform |
| `@biomejs/biome` | 11 | no: lint and format, a native binary per platform |
| `@playwright/test` | 3 | no: tests |
| `electron-builder`, `@electron/packager` | 277, 49 | packaging, not needed from a checkout |
| `eslint` with `typescript-eslint` | 95 | Biome's job, in more packages |
| `vitest` | 62 | not chosen |
| webpack with webpack-cli; with webpack-dev-server and source-map-loader too | 76; 244 | not needed for ES modules |
| `mocha` | 25 | not chosen |

- `electron`'s package declares no install script; its binary comes when `install-electron` or
  the first run fetches it: to verify.
- Kotlin/JS, which was looked at and dropped: JetBrains' kotlin-wrappers have `kotlin-electron`,
  which follows Electron's API (2026.12.3-45.5.0 is Electron 45.5.0's) and itself declares the
  npm package `electron`, and `kotlin-node`, Node 24's; none for xterm.js. Kotlin's Gradle plugin
  downloads Node.js and Yarn unless told to use the computer's own, keeps their lock file in
  `kotlin-js-store/`, bundles a browser target, which the renderer would be, with webpack, and
  tests a Node one with Mocha. Its docs don't say whether a renderer can go without webpack.

## What it would give

- **One program for both systems.** Electron has most of `waiting/macos-host.md`'s list for a Mac built
  in: `Notification`, `powerMonitor`'s resume, `app.requestSingleInstanceLock`,
  `shell.openExternal`, and a hidden title bar that keeps the traffic lights.
  Its keys come as the DOM's: ⌘ is `metaKey` and Control `ctrlKey`, with no swap to undo.
- **xterm.js with node-pty,** VS Code's own terminal, the same on both systems: no pyte, no
  qtermwidget, no `TerminalView`. The terminal is where Python with Qt is weakest on a Mac.
- **A newer Chromium, and fixes far more often,** though not the newest Chromium: see below.
- **A thicker wall around the page,** though not a better sandbox. The page's process gets
  Chromium's own sandbox in both, and on Ubuntu AppArmor's rule on user namespaces hits an
  Electron app as it hits `bin/horda`. Ubuntu ships profiles only for the Electron apps it knows,
  each at its install path (`code`, `slack`, `Discord`, `obsidian`, `signal-desktop`,
  `element-desktop`), so Horda would still need one of its own, for the checkout's
  `node_modules/electron/dist/electron` (`R_qt_webengine_sandbox` has how such a profile works).
  What differs is around the page. Qt WebEngine runs Chromium's network service and the GPU's
  work as threads of Horda's own process (`R_qt_webengine_sandbox`). Electron keeps Chrome's
  layout: a GPU process with a sandbox of its own, and a network process. A page that breaks out
  through the GPU's code, a common step in attacks on Chrome, lands there rather than in the
  process that holds the ssh connections.
- **Horda's own window in a sandboxed renderer too:** xterm.js parses a VM's bytes there, where
  qtermwidget parses them in C++ in Horda's own process (`D_qtermwidget`). Against pyte, Python
  and so memory-safe, the gain is small.

## Chromium in Electron (2026-12-20)

- A new major every eight weeks: 41 on 2026-03-10 with Chromium 146, 42 on 05-05 with 148, 43 on
  06-30 with 150, 44 on 08-24 with 152, 45 on 10-21 with 156. The newest three are supported.
- Chrome has had a new major every two weeks since 152: 156 on 2026-10-07, 160 on 2026-12-09.
  Electron 45 came two weeks after Chrome 156, and is four majors behind Chrome now.
- Each supported major gets a release every few days: seven of 45 between 12-02 and 12-18, and
  44 and 43 had one the same day as 45.8.2. 45's releases move its Chromium, from
  156.0.8078.114 to .159; every 43 since October names 150.0.7871.250, so an older major's version
  doesn't show what was brought back to it.
- Against Qt WebEngine (`R_qt_webengine_updates`): one Chromium for three months, patch releases
  18 to 104 days apart in 2026, and Fedora's days on top, but they reach a Fedora user with no
  work of Horda's. Ubuntu 26.04's Qt WebEngine is 6.10.2, published on 2026-02-28 and never
  updated since, so there Electron would be a gain outright. From a checkout, Electron's fixes
  reach a user only when Horda moves its lock file and the user pulls: `Q_electron_updates`.

## What it would cost

- **A complete rewrite:** about 15,500 lines in `horda/`, and about 11,800 in the tests and
  `bin/`. 34 of the 39 test files import Horda's modules, so only what drives the window from
  outside could stay (`Q_tests`).
- **The promise "Reviewable before it runs"** says Python, installed as its source; it
  would need rewording, and `D_reviewable` revisiting. Its threat stays whatever the
  stack, an attacker in a VM who would most like to change Horda: hence few packages, pinned and
  read, and builds that anyone can reproduce from the source. A bad package runs in the main
  process, past every sandbox.
- **node-pty is native code.** 1.1.0 (MIT) ships prebuilt binaries for macOS and Windows; on
  Linux its install compiles C++ with node-gyp, which needs a compiler, make and Python. It stands
  on node-addon-api, Node's stable ABI, so one build should serve every Electron version: to
  verify.
- **Its main process is Node with full rights.** The code-server page has to stay in a sandboxed
  view without Node: well documented, but one wrong setting hands a VM the host. What a renderer
  sends the main process is the border then, and Chromium's sandbox doesn't guard it. See
  "Configured right".
- **Horda ships Chromium's fixes,** by moving Electron in its lock file, and moving to a newer
  major at least as often as one drops out of support.
- **Electron's binary,** 121 MB zipped for macOS on arm64 (45.8.2).
- **Signing, if Horda were ever handed out as a download.** Electron leaves it to each app: its
  own macOS build (`electron-v45.8.2-darwin-arm64.zip`) has only the ad-hoc signature that the
  linker adds, with no Developer ID, no seal over the bundle (`_CodeSignature`) and no
  notarization ticket, so Gatekeeper refuses it once it is quarantined. Homebrew disabled its
  `electron` cask on 2026-09-01, for `fails_gatekeeper_check`. From a checkout, with Electron
  fetched by npm, nothing is quarantined and Gatekeeper never looks, as with Homebrew's Python;
  the Dock then says "Electron", unless Horda makes a bundle of its own there and signs it ad hoc
  (as `waiting/macos-host.md`'s `Q_app_bundle`). To verify in the macOS VM.
- **On a Mac, both put a page in Seatbelt.** A signed Electron app gets the Hardened Runtime,
  which keeps other programs on the Mac out of Horda's process, not a VM. Apple's App Sandbox
  would likely keep Horda from starting ssh and reading `~/.ssh`, so it is out for either.

## Configured right

Electron's security checklist, as it applies to Horda:

- The code-server page in a `WebContentsView` with the renderer's sandbox and context isolation,
  without Node, the defaults, and with no preload at all.
- Horda's own window with a preload that hands over a few named calls through `contextBridge`,
  never `ipcRenderer` itself; the main process checks each message's sender and arguments.
- `setWindowOpenHandler` refuses new windows, and a link goes to `shell.openExternal` only once
  checked, as `D_app_ports` checks a port today; `will-navigate` keeps a page at its address.
- `setPermissionRequestHandler` refuses a VM's page the camera, the microphone, notifications and
  the rest.
- A Content Security Policy on Horda's own pages, and nothing remote loaded into them.
- Electron's fuses, such as the one that turns off `ELECTRON_RUN_AS_NODE`: `Q_fuses`.

## Work for a Mac that stays

- Which keys (`waiting/macos-host.md`'s `Q_keys`): Option types characters, and macOS keeps ⌃← and ⌃→.
- The Dock's name and icon from a checkout, above.
- Files' hazards: APFS ignoring case, quarantine, macOS's privacy permissions.
- Telling that a page's process is sandboxed: `app.getAppMetrics()` gives each process a
  `sandboxed` flag on macOS and Windows: to verify, and Linux would keep `sandbox.py`'s way.
- Tests on a Mac (`waiting/macos-host.md`'s `Q_mac_tests`).

## Open questions

- `Q_source_form`: TypeScript compiled by `tsc`; TypeScript that Node runs by stripping its
  types, in the main process, with the renderer's compiled; or JavaScript with JSDoc types that
  `tsc` checks, built nowhere. Electron 45 runs Node 24.24, which runs TypeScript of erasable
  syntax alone by stripping its types; whether Electron's main process allows that is to verify,
  and a renderer can't. With JSDoc, what runs is what was read, a user's checkout needs only
  `npm ci --omit=dev`, and the types are wordier to write.
- `Q_esm`: the renderer's ES modules from `file://`, or from a protocol of Horda's own
  (`protocol.handle`)?
- `Q_electron_updates`: who moves Electron, and how often? A new major every eight weeks and three
  supported give each about 24 weeks. Could a user's `npm update electron` take a major's newest
  release without waiting for Horda?
- `Q_tests`: Playwright drives Electron through Chromium's DevTools protocol, so its keys are
  Chromium's own events, not the real keys that AGENTS.md asks for. `tests/desktop.py` sends real
  keys through mutter's RemoteDesktop to any window: keep the tests in Python, against the
  Electron window?
- `Q_pty`: node-pty's compile on Linux, and whether one build serves every Electron version.
- `Q_fuses`: setting a fuse rewrites Electron's binary; from a checkout on a Mac that breaks its
  ad-hoc signature unless it is signed again. Which fuses matter against an attacker in a VM,
  rather than one on the computer?

## Sources (2026-12-20)

- Package counts: the npm registry, `npm install --dry-run` with npm 9.2.0.
- Electron's releases and their Chromium and Node: releases.electronjs.org/releases.json;
  electronjs.org/docs/tutorial/electron-timelines.
- Chrome's stable releases: chromiumdash.appspot.com's `fetch_releases`.
- Electron's macOS build: its zip's file list and the launcher's signature, read over HTTP
  ranges from github.com/electron/electron/releases; Homebrew's cask:
  github.com/Homebrew/homebrew-cask's `Casks/e/electron.rb`; brew.sh/2025/11/12/homebrew-5.0.0.
- node-pty's prebuilt binaries: its 1.1.0 package's `prebuilds/` and `scripts/prebuild.js`.
- Kotlin/JS: kotlinlang.org/docs/js-project-setup.html, kotlinlang.org/docs/js-modules.html;
  `kotlin-electron`'s package.json in its klib on Maven Central.
- The checklist: electronjs.org/docs/latest/tutorial/security.
- Ubuntu's AppArmor profiles for Electron apps, unconfined with `userns` at each app's path:
  `/etc/apparmor.d` of Ubuntu 26.04, on the dev box.
