"""A host with the real Gateway on it, behind a real sshd, which Horda's own ssh reaches."""

import getpass
import shutil
import subprocess
import tempfile
from pathlib import Path

from tests.gateway.tests.host import Host
from tests.support.hosts import Hosts

_REAL = "/usr/bin:/usr/sbin"


class GatewayHost:
    """What `name` says is let in to once `set_up` got Horda's key, as the Gateway's setup does it.

    sshd here can log in nobody but the user who runs the tests, so Horda's ssh asks for them in the
    place of horda; any other ssh stays the stand-in for it that `hosts` has."""

    def __init__(self, hosts: Hosts) -> None:
        # Its sockets' names would be too long below pytest's folder.
        self._folder = Path(tempfile.mkdtemp(prefix="gw"))
        self.host = Host(self._folder)
        self._authorized = self._folder / "clients"
        self._authorized.touch()
        self.port = self.host.listen(self._authorized)
        self.name = f"127.0.0.1:{self.port}"
        for tool in ("ssh-keygen", "ssh-keyscan"):
            found = shutil.which(tool, path=_REAL)
            assert found is not None, f"the tests need {tool}"
            (hosts.bin / tool).symlink_to(found)
        stand_in = hosts.bin / "ssh"
        other = stand_in.resolve()
        stand_in.unlink()
        stand_in.write_text(
            "#!/bin/bash\n"
            f'[[ " $* " == *" -l horda "* ]] || exec {other} "$@"\n'
            f'exec /usr/bin/ssh "${{@/#horda/{getpass.getuser()}}}"\n'
        )
        stand_in.chmod(0o755)

    @property
    def fingerprint(self) -> str:
        """The line that the setup prints."""
        return self._printed(self._folder / "front-key.pub")

    def set_up(self, public_key: str) -> None:
        self._authorized.write_text(f"{public_key}\n")

    def logins(self) -> int:
        """How often somebody came with a key, that was taken or not."""
        log = (self._folder / "front-log").read_text()
        return log.count("Accepted publickey") + log.count("Connection closed by authenticating")

    def says(self, line: str) -> None:
        """In the place of the Gateway, something that says this."""
        self.host.program.write_text(f"#!/bin/sh\necho '{line}'\nsleep 60\n")

    def _printed(self, key: Path) -> str:
        command = ["ssh-keygen", "-l", "-f", str(key)]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

    def stop(self) -> None:
        self.host.close()
        shutil.rmtree(self._folder, ignore_errors=True)
