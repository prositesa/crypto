
from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import subprocess

AUTHOR = Path('C:/Users/NSDAA/CRYPTO/.cache/pt-tmp/p9-charter-full-ffcc81-author')
PROJECTION = AUTHOR / 'exact-projection'
RESULT = AUTHOR / 'retirement-ledger-channel-overlay'
CONFIG = AUTHOR / 'pyproject.toml'
RUFF = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
SERVER = 'src/trader_safebox/gate/server.py'
SBOX = 'src/trader_safebox/sbx.py'
BOOTSTRAP = 'src/trader_safebox/bootstrap.py'
IMAGE = 'deploy/router/supervisor_image.py'

def once(src: str, anchor: str, value: str) -> str:
    assert src.count(anchor) == 1, (anchor, src.count(anchor))
    return src.replace(anchor, value, 1)

def server(text: str) -> str:
    text = once(text, 'from trader_safebox.vault.clock import Clock\n', 'from trader_safebox.vault.clock import Clock, SystemClock\n')
    text = once(text, 'class GateWriteAbortedError(RuntimeError):\n',
        'class ListenerRetirementError(BaseExceptionGroup[BaseException]):\n'
        '    """Physical listener retirement could not be proved within its original bounds."""\n\n\n'
        'class GateWriteAbortedError(RuntimeError):\n')
    text = once(text, '        self._bound_path: tuple[int, int] | None = None\n'
                      '        self._clock = clock\n', '        self._bound_path: tuple[int, int] | None = None\n')
    text = once(text, '        owner = _MaintenanceRootOwner(self._address)\n'
                      '        self._maintenance_owner = owner\n        if (\n',
                      '        if (\n')
    text = once(text, '        try:\n            self._socket = owner.open()\n',
                      '        owner = _MaintenanceRootOwner(self._address)\n'
                      '        self._maintenance_owner = owner\n'
                      '        try:\n            self._socket = owner.open()\n')
    text = once(text,
        '        except BaseException:\n'
        '            self._stopping.set()\n'
        '            try:\n'
        '                owner.close()\n'
        '            finally:\n'
        '                if self._thread is not None and self._thread.ident is not None:\n'
        '                    self._thread.join(THREAD_JOIN_S)\n'
        '                self._socket = None\n'
        '                if self._thread is None or not self._thread.is_alive():\n'
        '                    self._thread = None\n'
        '            raise\n\n'
        '    def _stop_root_maintenance',
        '        except BaseException as primary:\n'
        '            try:\n'
        '                self._stop_root_maintenance(owner)\n'
        '            except ListenerRetirementError as cleanup:\n'
        '                raise ListenerRetirementError(\n'
        '                    "maintenance listener startup and retirement", [primary, cleanup]\n'
        '                ) from None\n'
        '            except BaseException as cleanup:  # noqa: BLE001 -- Retain both independent failures.\n'
        '                raise BaseExceptionGroup(\n'
        '                    "maintenance listener startup and retirement", [primary, cleanup]\n'
        '                ) from None\n'
        '            raise\n\n'
        '    def _stop_root_maintenance')
    text = once(text, '            finally:\n'
                      '                self._handshakes.release()\n'
                      '                with self._lock:\n'
                      '                    self._pending_hello.pop(thread, None)\n',
                      '            finally:\n'
                      '                with self._lock:\n'
                      '                    self._pending_hello.pop(thread, None)\n'
                      '                self._handshakes.release()\n')
    text = once(text, '        deadline = self._clock.monotonic_ns() + int(THREAD_JOIN_S * 1_000_000_000)\n'
                      '        self._join_local(accept, self._remaining_join(deadline), failures)\n'
                      '        for thread, _ in pending:\n'
                      '            self._join_local(thread, self._remaining_join(deadline), failures)\n',
                      '        clock = SystemClock()\n' '        deadline = clock.monotonic_ns() + int(THREAD_JOIN_S * 1_000_000_000)\n'
                      '        self._join_local(accept, max(0.0, (deadline - clock.monotonic_ns()) / 1_000_000_000), failures)\n'
                      '        for thread, _ in pending:\n'
                      '            self._join_local(thread, max(0.0, (deadline - clock.monotonic_ns()) / 1_000_000_000), failures)\n')
    text = once(text, '            raise BaseExceptionGroup("local listener retirement unconfirmed", failures)\n\n'
                      '    def _remaining_join(self, deadline: int) -> float:\n'
                      '        return max(0.0, (deadline - self._clock.monotonic_ns()) / 1_000_000_000)\n',
                      '            raise ListenerRetirementError("local listener retirement unconfirmed", failures)\n')
    return once(text, '        if thread.ident is not None:\n'
                      '            thread.join(wait)\n'
                      '        if thread.is_alive():\n',
                      '        if thread.ident is not None:\n'
                      '            try:\n'
                      '                thread.join(wait)\n'
                      '            except BaseException as error:  # noqa: BLE001 -- Keep the join failure and inspect actual liveness.\n'
                      '                failures.append(error)\n'
                      '        if thread.is_alive():\n')

def sbx(text: str) -> str:
    text = once(text, '    Listener,\n    NoDispatcher,\n',
                      '    Listener,\n    ListenerRetirementError,\n    NoDispatcher,\n')
    text = once(text, '    stores: tuple[object, ...]\n\n\n'
                      'def serve(',
                      '    stores: tuple[object, ...]\n\n\n'
                      'def bootstrap_retirement_unconfirmed(error: BaseException) -> bool:\n'
                      '    """Whether a live listener may still be using a bootstrap owner or key intake."""\n'
                      '    if isinstance(error, ListenerRetirementError):\n'
                      '        return True\n'
                      '    retention = getattr(error, "_sbox_run_retention", None)\n'
                      '    return isinstance(retention, _RunRetention) and any(\n'
                      '        isinstance(owner, Listener) for owner in retention.owners\n'
                      '    )\n\n\n'
                      'def _require_bound_ledger(ledger: Ledger, bound: BoundState) -> None:\n'
                      '    first = ledger.first_row()\n'
                      '    if first is None or first.sha256 != bound.binding.sbox_db_genesis_sha256:\n'
                      '        raise LedgerError("SBOX_START_GENESIS_REFUSED")\n\n\n'
                      'def serve(')
    text = once(text, '    (layout.state / "journal").mkdir(mode=0o700, exist_ok=True)\n'
                      '    ledger = Ledger(layout.state / "sbox.db", clock=clock, create=seams.bound_state is None)\n',
                      '    journal_dir = layout.state / "journal"\n'
                      '    bound = seams.bound_state\n'
                      '    if bound is None:\n'
                      '        journal_dir.mkdir(mode=0o700, exist_ok=True)\n'
                      '    ledger = Ledger(layout.state / "sbox.db", clock=clock, create=bound is None)\n'
                      '    start_attempted = False\n')
    text = once(text, '    try:\n        ledger.start_run(boot_id=boot_id)\n'
                      '        journal = Journal(layout.state / "journal", boot_id=boot_id, clock=clock)\n',
                      '    try:\n'
                      '        if bound is not None:\n'
                      '            _require_bound_ledger(ledger, bound)\n'
                      '            journal_dir.mkdir(mode=0o700, exist_ok=True)\n'
                      '        start_attempted = True\n'
                      '        ledger.start_run(boot_id=boot_id)\n'
                      '        journal = Journal(journal_dir, boot_id=boot_id, clock=clock)\n')
    text = once(text, '        try:\n'
                      '            # An exception is unclean and counts towards SBOX_UNSTABLE.\n'
                      '            ledger.stop_run(clean=clean)\n'
                      '        except BaseException as error:  # noqa: BLE001 -- Closing the independent descriptor is still required.\n'
                      '            failures.append(error)\n',
                      '        if start_attempted:\n'
                      '            try:\n'
                      '                # An exception is unclean and counts towards SBOX_UNSTABLE.\n'
                      '                ledger.stop_run(clean=clean)\n'
                      '            except BaseException as error:  # noqa: BLE001 -- Closing the independent descriptor is still required.\n'
                      '                failures.append(error)\n')
    return once(text,
        '    try:\n'
        '        if init_owner is not None or import_owner is not None:\n'
        '            listener.start_root_maintenance(\n'
        '                clock, import_owner=import_owner, init_owner=init_owner, tls_owner=tls_owner\n'
        '            )\n'
        '        else:\n'
        '            listener.start_root_maintenance(clock)\n'
        '        _write_status(layout, "UNRESTORED", clock)\n'
        '        while not stop.wait(FLUSH_EVERY_S):\n'
        '            listener.refusals.flush()\n'
        '            _write_status(layout, "UNRESTORED", clock)\n'
        '    finally:\n'
        '        listener.stop()\n'
        '    return 78\n',
        '    if init_owner is not None or import_owner is not None:\n'
        '        listener.start_root_maintenance(\n'
        '            clock, import_owner=import_owner, init_owner=init_owner, tls_owner=tls_owner\n'
        '        )\n'
        '    else:\n'
        '        listener.start_root_maintenance(clock)\n'
        '    try:\n'
        '        _write_status(layout, "UNRESTORED", clock)\n'
        '        while not stop.wait(FLUSH_EVERY_S):\n'
        '            listener.refusals.flush()\n'
        '            _write_status(layout, "UNRESTORED", clock)\n'
        '    except BaseException as primary:\n'
        '        try:\n'
        '            listener.stop()\n'
        '        except ListenerRetirementError as cleanup:\n'
        '            raise ListenerRetirementError(\n'
        '                "maintenance run and retirement", [primary, cleanup]\n'
        '            ) from None\n'
        '        except BaseException as cleanup:  # noqa: BLE001 -- Retain the run error and cleanup error.\n'
        '            raise BaseExceptionGroup("maintenance run and retirement", [primary, cleanup]) from None\n'
        '        raise\n'
        '    listener.stop()\n'
        '    return 78\n')

def bootstrap(text: str) -> str:
    text = once(text, '    owned_fd = True\n', '    owned_fd = True\n    owners_unretired = False\n')
    return once(text, '    except (OSError, ValueError):\n'
                      '        return 78\n'
                      '    finally:\n'
                      '        try:\n'
                      '            _close_owners(tls_owner, initializer, owner)\n'
                      '        finally:\n'
                      '            if intake is not None:\n'
                      '                for key in (intake.current, intake.next):\n'
                      '                    if key is not None:\n'
                      '                        key.wipe()\n'
                      '            if owned_fd:\n'
                      '                with suppress(OSError):\n'
                      '                    os.close(_FD)\n',
                      '    except BaseException as error:\n'
                      '        owners_unretired = sbx.bootstrap_retirement_unconfirmed(error)\n'
                      '        if owners_unretired or not isinstance(error, (OSError, ValueError)):\n'
                      '            raise\n'
                      '        return 78\n'
                      '    finally:\n'
                      '        try:\n'
                      '            if not owners_unretired:\n'
                      '                try:\n'
                      '                    _close_owners(tls_owner, initializer, owner)\n'
                      '                finally:\n'
                      '                    if intake is not None:\n'
                      '                        for key in (intake.current, intake.next):\n'
                      '                            if key is not None:\n'
                      '                                key.wipe()\n'
                      '        finally:\n'
                      '            if owned_fd:\n'
                      '                with suppress(OSError):\n'
                      '                    os.close(_FD)\n')

def image(text: str) -> str:
    text = once(text, 'def _channel_bytes(\n'
                      '    *, write_status: bool, extended: bool = False, session_liveness: bool = False\n'
                      ') -> bytes:\n'
                      '    if extended and not write_status:\n'
                      '        raise ValueError("extended policy requires write.status")\n'
                      '    if session_liveness and not extended:\n'
                      '        raise ValueError("session liveness requires extended policy")\n',
                      'def _channel_bytes(*, write_status: bool, extended: bool = False) -> bytes:\n'
                      '    if extended and not write_status:\n'
                      '        raise ValueError("extended policy requires write.status")\n')
    text = once(text, '                    "trader.sbox-channel.policy.v4"\n'
                      '                    if session_liveness\n'
                      '                    else "trader.sbox-channel.policy.v3"\n',
                      '                    "trader.sbox-channel.policy.v3"\n')
    text = once(text, '                    + (["stream.session"] if session_liveness else [])\n', '')
    text = once(text, '_EXTENDED_CHANNEL_BYTES: Final = _channel_bytes(write_status=True, extended=True)\n'
                      '_STATUS_CHANNEL_BYTES: Final = _channel_bytes(write_status=True)\n'
                      '_CHANNEL_BYTES: Final = _channel_bytes(write_status=True, extended=True, session_liveness=True)\n',
                      '_STATUS_CHANNEL_BYTES: Final = _channel_bytes(write_status=True)\n'
                      '_CHANNEL_BYTES: Final = _channel_bytes(write_status=True, extended=True)\n')
    return once(text, '                    _EXTENDED_CHANNEL_BYTES,\n', '')

paths = {SERVER: server, SBOX: sbx, BOOTSTRAP: bootstrap, IMAGE: image}
def format_checked(path: str, text: str) -> str:
    command = (RUFF, 'format', '--config', str(CONFIG), '--no-cache', '--stdin-filename', path, '-')
    text = subprocess.check_output(command, input=text.encode()).decode().replace('\r\n', '\n')
    for args in (('check',), ('format', '--check')):
        check = subprocess.run((RUFF, *args, *command[2:]), input=text.encode(), capture_output=True)
        assert check.returncode == 0, (path, check.stdout.decode(), check.stderr.decode())
    compile(text, path, 'exec', dont_inherit=True)
    return text

candidate: dict[str, str] = {}
for path, author in paths.items():
    before = (PROJECTION / path).read_bytes().decode()
    after = format_checked(path, author(before))
    candidate[path] = after
    assert before != after and '\r' not in after
    print(path, len(after.encode()), flush=True)
RESULT.mkdir(exist_ok=False)
for path, text in candidate.items():
    dest = RESULT / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(text.encode())

