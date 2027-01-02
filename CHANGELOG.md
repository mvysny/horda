# Changelog

What each release of Horda brings to those who use it. A release's notes on GitHub are its part of this file. How to install or update: https://horda-ai.de/install/.

## 0.3 (not released yet)

New:

- A copy in Files that waits for your answer, whether to replace a file, puts a bell on its tab while you are in another one, and shows a desktop notification while you are in another app. See https://horda-ai.de/files/.
- A file's path in a terminal is underlined under the pointer while Shift is held, so that you see what a click opens. See https://horda-ai.de/use/.
- Horda says at the bottom of Projects when a newer release is out, with a button that opens its page. For that it asks GitHub at each start and once a day; it downloads nothing, and the preferences turn it off. See https://horda-ai.de/install/#update.
- Alt+T, then S opens the skills that your coding agents have in the VM, such as `~/.claude/skills`, as a project. Projects doesn't list that folder, as it is hidden. See https://horda-ai.de/use/.
- In Files, Right goes into the folder under the cursor, and Left to the folder above. See https://horda-ai.de/keys/.

Changed:

- The tabs are at the left side of the window, one under the other, no longer in a title bar at the top, so terminals and the IDE have the window's whole height. Alt+Q, or the button above the tabs, collapses them to a narrow strip of icons, without the buttons that minimize, maximize and close the window, and a drag of the edge between them and the page makes them wider or narrower; Horda remembers both. What an agent is at has up to two lines under its tab's title. See https://horda-ai.de/use/#tabs.
- Horda starts maximized, as terminals and the IDE are the better the more room they have. A double click on an empty place below the tabs, or the button above them, makes the window smaller. See https://horda-ai.de/use/#tabs.
- A click on a link in a terminal whose text is its very address opens it at once, without Shift and without a popup that says the same address again. See https://horda-ai.de/use/.
- The tab for Orca is now marked experimental: it works with your version of Orca or it doesn't, and no more is planned for it. See https://horda-ai.de/orca/.
- A tab whose program waits for you, such as Claude Code with a question, shows a speech bubble in place of a question mark in a diamond, which looked like a character that the font lacks. See https://horda-ai.de/use/#working-waiting-or-done.
- The row of a VM that was just started says that it boots, with why it doesn't answer yet, and has the VM's folders within seconds of its boot, no longer up to half a minute later.
- Start is the last button in a VM's row, where Shut down is once the VM runs, no longer in front of Terminal.

Fixed:

- A page of code-server or Orca has a network of its own with nothing in it, one more barrier between a VM and the client machine's network. So the toast about the network namespace, at the first such tab of each start, is gone. See https://github.com/mvysny/horda/issues/32.
- Horda could crash, very seldom, right after a key was picked in Alt+T's menu.
- The line under a web address in a terminal is below its letters; at some sizes and scales it went through them.
- The buttons that minimize, maximize and close the window are as light as its text in a dark window; Maximize was hardly to be seen there.

## 0.2 (2026-12-30)

**There is no way back to 0.1 with your hosts:** 0.2 takes over what 0.1 kept, but 0.1 can't read what 0.2 writes.

New:

- Terminals can be kept by herdr-core in place of tmux, which stays the default. Pick it in the preferences if you want your agents on your phone too: https://horda-ai.de/herdr/.
- A wheel turns on the tab of a program that works, and under the tab's title is what it is at, such as Claude Code's current step.
- A terminal session that was started in a VM without Horda gets a tab while Horda runs, no longer only as it starts.
- About, beside Preferences, says which Horda runs: its version, commit and day, and its Qt and Chromium.
- Files colours the names, as `ls` does: folders blue, links cyan, links that lead nowhere red, programs green.

Changed:

- The download is 120 MB rather than 195, and installed Horda takes half the space.
- Horda asks for four permissions fewer, which came with KDE's runtime and which it never used.
- The machines that run your VMs are called hosts, no longer boxes.
- Buttons that lose something for good are red: ending a session, deleting, replacing a file.
- A tab's tooltip has the VM, the folder and the program on a line each.

Fixed:

- After Alt+T and a key typed quickly, the window could stay without the keyboard.
- Now and then a new terminal didn't open, with "Signal source has been deleted".
- The search for folders held up the typing.

Under the hood:

- Chromium has the security fixes that Flathub had on 2026-12-22, as in 0.1.
- fzf, which searches the folders, is 0.77.0.
- From this release on, GitHub lets nobody change a release's file or tag once it is out: https://horda-ai.de/install/#check-the-file.

## 0.1 (2026-12-26)

The first release of Horda: your projects as tabs of one window, whichever VM they live in. Its Chromium has the security fixes that Flathub had on 2026-12-22.
