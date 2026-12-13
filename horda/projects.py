"""The projects in a VM: every git repository under ~/work."""

from dataclasses import dataclass

from horda.config import VM

# Runs in the VM's login shell, so it has to mean the same in bash and fish. Names end with NUL,
# the one character a path can't contain.
LIST_COMMAND = r"find ~/work -maxdepth 4 -name .git -type d -prune -printf '%h\0'"


@dataclass(frozen=True)
class Project:
    """A folder in a VM. The path comes from the VM: show it as plain text, never as markup."""

    vm: VM
    path: str

    @property
    def name(self) -> str:
        return self.path.rstrip("/").rsplit("/", 1)[-1]

    def matches(self, typed: str) -> bool:
        """Whether the name contains what was typed, ignoring case."""
        return typed.strip().casefold() in self.name.casefold()


def parse(vm: VM, output: bytes) -> list[Project]:
    """Reads what LIST_COMMAND printed in that VM."""
    return [Project(vm, path.decode(errors="replace")) for path in output.split(b"\0") if path]
