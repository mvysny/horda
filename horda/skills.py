"""Where a VM keeps the user's own skills, what its coding agents read in any project: Alt+T's S
opens that folder as a project, which Projects doesn't list, as it is hidden. See D_skills."""

FOLDERS = (
    ".claude/skills",
    ".agents/skills",
    ".config/opencode/skills",
    ".gemini/skills",
    ".copilot/skills",
    ".cursor/skills",
)
"""Below the home folder, the first that is there wins: Claude Code's, the one that most others
share, and then each one's own (R_skills_folders)."""

FIND_COMMAND = (
    f"for each in {' '.join(FOLDERS)}; do if test -d ~/$each; then echo $each; break; fi; done"
)
"""For `sh`: prints the first of FOLDERS that is a folder, or a link to one; or nothing."""


def found(output: bytes) -> str | None:
    """The folder that FIND_COMMAND printed, None if the VM has none: one of FOLDERS, whatever
    the VM says."""
    said = output.decode(errors="replace").strip()
    return next((folder for folder in FOLDERS if folder == said), None)
