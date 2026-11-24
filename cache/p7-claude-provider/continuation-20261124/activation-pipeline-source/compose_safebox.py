"""Bounded CACHE source edits only; do not execute/import product modules."""

import hashlib
from pathlib import Path

OUT = Path(__file__).parent
SRC = OUT / "source"


def edit(relative: str, old: str, new: str, count: int = 1) -> None:
    path = SRC / relative
    source = path.read_text(encoding="utf-8")
    assert source.count(old) == count, (relative, old[:80], source.count(old))
    path.write_text(source.replace(old, new), encoding="utf-8", newline="\n")


server = "src/trader_safebox/gate/server.py"
text = (SRC / server).read_text()
if "\nimport stat\n" not in text:
    edit(server, "\nimport socket\n", "\nimport socket\nimport stat\n")
needle = "    @property\n    def connection_count(self) -> int:\n        return self._admission.connection_count\n"
addition = '''    def local_health(self) -> dict[str, str | int]:
        """Facts of this actual listening socket, never a caller ready flag."""
        with self._lock:
            listener = self._socket
            if listener is None or self._stopping.is_set() or self._thread is None or not self._thread.is_alive():
                raise ServerError("local listener unavailable")
            fd_info = os.fstat(listener.fileno())
            path_info = os.stat(self._address, follow_symlinks=False)
            if (
                listener.getsockname() != self._address
                or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
                or not stat.S_ISSOCK(fd_info.st_mode)
                or not stat.S_ISSOCK(path_info.st_mode)
                or path_info.st_uid != os.geteuid()
            ):
                raise ServerError("local listener identity differs")
            return {"name": self._name, "path": self._address, "fd_device": fd_info.st_dev,
                    "fd_inode": fd_info.st_ino, "path_device": path_info.st_dev,
                    "path_inode": path_info.st_ino, "uid": path_info.st_uid,
                    "mode": stat.S_IMODE(path_info.st_mode)}

'''
edit(server, needle, addition + needle)

edit("src/trader_safebox/gate/conn.py", "frozenset({_ROOT_IMPORT_VERB, _ROOT_INIT_VERB})", 'frozenset({_ROOT_IMPORT_VERB, _ROOT_INIT_VERB, "release.export"})')
peer_path = "src/trader_safebox/data/peers.toml"
edit(peer_path, '  "init", "restore", "vault", "vault.import_legacy",\n', '  "init", "restore", "vault", "vault.import_legacy",\n  "release.health", "release.export", "approval.initialize",\n')
peer_hash = hashlib.sha256((SRC / peer_path).read_bytes()).hexdigest()
peers_path = "src/trader_safebox/gate/peers.py"
peers_text = (SRC / peers_path).read_text()
line = next(line for line in peers_text.splitlines() if line.startswith("_MATRIX_SHA256 = "))
edit(peers_path, line, f'_MATRIX_SHA256 = "{peer_hash}"')

sbx = "src/trader_safebox/sbx.py"
edit(sbx, "    held_pins: PinTable | None = None\n", '    bound_state: BoundState | None = None\n    """The actual native bound bootstrap context; never a release confirmation."""\n    held_pins: PinTable | None = None\n')
edit(sbx, '    ledger = Ledger(layout.state / "sbox.db", clock=clock)\n', '    ledger = Ledger(layout.state / "sbox.db", clock=clock, create=seams.bound_state is None)\n')
edit(sbx, '                    book=book,\n', '                    book=book, startup_report=report,\n')
edit(sbx, '    book: tuple[Consent, Mailer | None],\n) -> int:\n', '    book: tuple[Consent, Mailer | None],\n    startup_report: selftest.SelftestReport | None = None,\n) -> int:\n')
edit(sbx, '    web: _WebStores | None,\n) -> list[Listener]:\n    """sbox.sock, root.sock', '    web: _WebStores | None,\n    startup_report: selftest.SelftestReport | None = None,\n) -> list[Listener]:\n    """sbox.sock, root.sock')
edit(sbx, '    listeners = [\n        Listener(\n            GATE_SOCKET,', '''    listeners: list[Listener] = []
    root_handler = serve_root(_root_table(seams, consent, web), clock)
    if seams.bound_state is not None:
        from trader_safebox.attestd.confirmed_slot import RootConfirmedSlotReader
        from trader_safebox.attestd.export_owner import ExportOwner
        from trader_safebox.attestd.start_health import LocalStartHealth
        from trader_safebox.gate.rootsock import serve_root_owned

        if startup_report is None:
            raise ValueError("actual start selftest result unavailable")
        local = LocalStartHealth(seams.bound_state, ledger, clock, startup_report, listeners)
        export = ExportOwner.from_bound_state(seams.bound_state, ledger, clock,
                                             confirmation=RootConfirmedSlotReader())
        root_handler = serve_root_owned(_root_table(seams, consent, web), clock,
            native_handlers={"release.health": local.health,
                             "approval.initialize": local.initialize_approval},
            descriptor_handlers={"release.export": export.handle})
    listeners.extend([
        Listener(
            GATE_SOCKET,''')
edit(sbx, '            handler=serve_root(_root_table(seams, consent, web), clock),\n', '            handler=root_handler,\n')
edit(sbx, '    ]\n    return listeners + _side_listeners(\n', '    ])\n    listeners.extend(_side_listeners(\n')
edit(sbx, '        ledger=ledger, clock=clock, pins=pins, web=web,\n    )  # fmt: skip\n', '        ledger=ledger, clock=clock, pins=pins, web=web,\n    ))  # fmt: skip\n    return listeners\n')
edit(sbx, '            clock=clock, web=web,\n        )  # fmt: skip\n', '            clock=clock, web=web, startup_report=startup_report,\n        )  # fmt: skip\n')
edit(sbx, '        keys=VaultKeys(KeyManager(bound.vault, clock)),\n', '        keys=VaultKeys(KeyManager(bound.vault, clock)),\n        bound_state=bound,\n')
print("Prepared actual normal-bound SafeBox composition; CACHE only")
