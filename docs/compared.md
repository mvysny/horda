---
title: Compared to other tools
nav_order: 12
---

# Compared to other tools

[Why Horda at all](https://github.com/mvysny/horda#why-yet-another-agentic-ide) is in its README. Other tools do a part of
what it does:

- **Agent apps,** such as Orca, AgentMux and agent-session-manager-desktop, show your projects on
  other machines over ssh and keep the agents running there. The smaller two start no VM and run the
  agents as you, with nothing between them and the rest of the machine. Orca is a whole IDE that
  installs a server of its own on every machine it reaches, and can start a sandbox per worktree at a
  cloud provider or in Docker. Their editors are their own, not VS Code. Orca runs inside a VM too,
  and Horda then shows it in a tab, see [Orca](orca.md).
- **Sandboxes for agents,** such as vmforai and sadbox, keep each project in a VM of its own, which
  they make on the computer you run them on; sadbox also decides what the VM may reach on the
  network. vmforai works in a terminal and sadbox in a browser tab, and neither has VS Code.
- **VS Code with Remote - SSH** gives you VS Code itself on another machine, but its window runs on
  the client machine, and Microsoft's own note says that "a compromised remote could use the VS Code
  Remote connection to execute code on your local machine". DevPod connects the IDE on the client
  machine to a workspace elsewhere too, and so does Coder Desktop, which needs a Coder server and has
  no Linux version.

What each of them does, and where its docs say so, is in [design/research.md](https://github.com/mvysny/horda/blob/master/design/research.md),
from `R_vscode_remote_ssh` on, as the docs stood on 2026-12-14.
