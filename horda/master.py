"""One connection to a VM that its terminals share."""

import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QTimer

from horda import gateway, process, ssh, wake, way
from horda.boxes import VM
from horda.gateway import Keys
from horda.guard import Guard
from horda.host import HOST
from horda.way import Direct, Way

READY = ssh.in_sh("while echo ready; do sleep 2; done")
"""What the connection runs: a line once it is up, and one every two seconds after, which says that
it still answers. It ends when its output has nowhere to go any more."""

QUIET_SECONDS = 5
"""How long the connection may say nothing after this computer woke up before it is taken for dead
and made anew. The sessions that go through it would otherwise wait until ssh noticed, 15 seconds,
before connecting by themselves (R_ssh_master)."""

OnReady = Callable[[Way], None]
"""Gets the way into the VM: over the shared connection, or without it if it couldn't be made."""


class Master:
    """A connection to the VM that its terminals open their sessions on, through a control socket of
    Horda's, so that a session costs no handshake: from when the first terminal holds it until the
    last one lets go. See D_shared_connections.

    Connects when a terminal asks for it and it isn't up. A session that the VM's sshd refuses on
    it, beyond its MaxSessions, connects by itself (R_ssh_master), to the address the connection was
    given. Made anew after a wake if it says nothing. Once `guard` refuses VMs whose network isn't
    clean, one made without that check takes no new sessions, and the next is refused; those on it
    go on, as an open connection does (D_vm_keys).
    """

    def __init__(self, vm: VM, guard: Guard, keys: Keys) -> None:
        self.vm = vm
        self._guard = guard
        self._keys = keys
        self._holders = 0
        self._attempt = 0
        """Counted up when a connection starts or ends; what is under way for another is dropped."""
        self._connecting = False
        self._made = 0
        """How many connections were made, which names each one's socket: one that ends by itself
        takes its socket away, and must not take a later one's."""
        self._route: ssh.Route | None = None
        """Where the VM was found, while the connection is up."""
        self._socket: Path | None = None
        self._stop: Callable[[], None] | None = None
        """What ends the connection, while it connects or is up."""
        self._retired: list[Callable[[], None]] = []
        """What ends the connections that take no new sessions, ended with the last terminal."""
        self._waiting: list[tuple[OnReady, Callable[[str], None]]] = []
        self._quiet = wake.Quiet(QUIET_SECONDS, self._too_quiet)
        """After a wake, makes the connection anew unless it says something first."""
        self._unwake: Callable[[], None] = lambda: None

    def start_vm(self, on_done: Callable[[str | None], None]) -> None:
        """Starts the VM, unless it runs already; `on_done` gets why it didn't, or None."""
        gateway.start(self._keys, self.vm, on_done)

    def hold(self) -> Callable[[], None]:
        """Keeps the connection, once made, until what this returns is called."""
        self._holders += 1
        if self._holders == 1:
            self._unwake = HOST.watch_wake(self._woken)
        let_go = False

        def release() -> None:
            nonlocal let_go
            if let_go:
                return
            let_go = True
            self._holders -= 1
            if self._holders > 0:
                return
            self._unwake()
            self._unwake = lambda: None
            self._waiting.clear()
            self._end()
            for stop in self._retired:
                stop()
            self._retired.clear()

        return release

    def reach(
        self, on_ready: OnReady, on_problem: Callable[[str], None], *, sure: bool = False
    ) -> None:
        """Calls `on_ready` once connected, or `on_problem` with why it doesn't connect; never at
        once, also if it is connected already. After a wake, once the connection said it still
        answers, or once it was made anew. Only while held.

        Through a Gateway there is nothing to connect: it keeps the connection to the VM, and the
        one to the box is horda.box_watch's. With `sure`, the VM is asked first whether it answers,
        for a caller that couldn't tell the Gateway's refusal from the VM's own words."""
        if self.vm.box.host is not None:

            def found(there: Way) -> None:
                def answered(answer: process.Answer) -> None:
                    if answer.error is None:
                        on_ready(there)
                    else:
                        on_problem(answer.error)

                if sure:
                    there.ask("true", answered)
                else:
                    on_ready(there)

            way.find(self.vm, self._keys, self._guard.only_clean, found, on_problem)
            return
        if self._route is not None and self._guard.only_clean and not self._route.clean:
            self._retire()
        if self._route is not None and not self._quiet.waiting:
            known = Direct(self.vm, self._route, str(self._socket))
            QTimer.singleShot(0, lambda: on_ready(known))
            return
        self._waiting.append((on_ready, on_problem))
        if self._route is None and not self._connecting:
            self._connect()

    def ask(
        self,
        command: str,
        on_answer: Callable[[process.Answer], None],
        fine: tuple[int, ...] = (0,),
        stdin: bytes | None = None,
    ) -> None:
        """Runs a `sh` command in the VM to its end, as `process.ask` does, over the connection,
        which it holds until then. If the VM can't be reached, the answer's error says why, with
        advice."""
        release = self.hold()

        def located(way: Way) -> None:
            def answered(answer: process.Answer) -> None:
                release()
                on_answer(answer)

            way.ask(ssh.in_sh(command), answered, stdin, fine)

        def unreachable(problem: str) -> None:
            release()
            on_answer(process.Answer(b"", problem, None))

        self.reach(located, unreachable)

    def _connect(self) -> None:
        self._attempt += 1
        attempt = self._attempt
        self._connecting = True

        def located(route: ssh.Route) -> None:
            if attempt == self._attempt:
                self._start(route)

        def failed(problem: str) -> None:
            if attempt == self._attempt:
                self._failed(problem)

        ssh.locate(self.vm, self._guard.only_clean, located, failed)

    def _start(self, route: ssh.Route) -> None:
        attempt = self._attempt
        self._made += 1
        socket = ssh.control(f"terminals {self.vm.id} {self._made}")
        try:
            ssh.fresh_socket(socket)
        except OSError as e:
            logging.getLogger(__name__).warning(
                "the terminals of %s share no connection: %s", self.vm.label, e
            )
            self._connecting = False
            self._tell(lambda on_ready, _: on_ready(Direct(self.vm, route)))
            return
        self._socket = socket
        up = False

        def said(line: str) -> None:
            """It is up, or after a wake still answers."""
            nonlocal up
            if attempt != self._attempt:
                return
            self._quiet.heard()
            if not up:
                up = True
                self._connecting = False
                self._route = route
            self._tell(lambda on_ready, _: on_ready(Direct(self.vm, route, str(socket))))

        def ended(reason: str) -> None:
            if attempt != self._attempt:
                return
            self._stop = None
            if up:
                self._end()  # the sessions on it end too, and their terminals connect again
            else:
                self._failed(ssh.advice_for_vm(self.vm, route, reason or "the connection ended"))

        self._stop = process.follow(ssh.in_vm(self.vm, route, READY, str(socket)), said, ended)

    def _failed(self, problem: str) -> None:
        self._end()
        self._tell(lambda _, on_problem: on_problem(problem))

    def _tell(self, call: Callable[[OnReady, Callable[[str], None]], None]) -> None:
        waiting, self._waiting = self._waiting, []
        for on_ready, on_problem in waiting:
            call(on_ready, on_problem)

    def _end(self) -> None:
        """Ends the connection, if there is one; the next session asked for connects anew."""
        self._attempt += 1
        self._connecting = False
        if self._stop is not None:
            self._stop()
            self._stop = None
        self._forget()

    def _retire(self) -> None:
        """The connection takes no new sessions; those on it go on until the last terminal lets
        go."""
        self._attempt += 1
        if self._stop is not None:
            self._retired.append(self._stop)
            self._stop = None
        self._forget()

    def _forget(self) -> None:
        """A killed ssh leaves its socket behind, and a session would say so in its terminal before
        connecting by itself (R_ssh_master)."""
        if self._socket is not None:
            self._socket.unlink(missing_ok=True)
        self._route = self._socket = None
        self._quiet.heard()

    def _woken(self) -> None:
        """The connection may be dead, and ssh would take a while to notice."""
        if self._stop is not None:
            self._quiet.woken()

    def _too_quiet(self) -> None:
        """The sessions that went through it connect by themselves once it is gone; those that
        asked for it since the wake get a new one."""
        self._end()
        if self._waiting:
            self._connect()
