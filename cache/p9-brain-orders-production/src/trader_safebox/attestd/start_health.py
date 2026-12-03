"""Local startup facts from the actual bound SafeBox and its actual listeners.

Root still owns source eligibility, its child and actual sbweb TLS observation.
These native read facts are never READY, a slot confirmation or LIVE permission.
Approval-key creation is a separate explicit admitted Root action only.
"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Final

from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.ledger import LedgerKind
from trader_safebox.vault.errors import KeyNotFoundError
from trader_safebox.vault.import_legacy import _native_runtime
from trader_safebox.vault.keys import KeyManager

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from trader_safebox.gate.admission import AcceptedConnection
    from trader_safebox.gate.server import Listener
    from trader_safebox.ledger import Ledger
    from trader_safebox.selftest import SelftestReport
    from trader_safebox.vault.clock import Clock
    from trader_safebox.vault.init_owner import BoundState

HEALTH_REQUEST: Final = "trader.sbox.local-health-request.v1"
HEALTH_RESULT: Final = "trader.sbox.local-health.v1"
APPROVAL_REQUEST: Final = "trader.sbox.approval-init.v1"
APPROVAL_RESULT: Final = "trader.sbox.approval-key.v1"
_OPERATION: Final = re.compile(r"[0-9a-f]{32}")
_BOOT: Final = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


class LocalHealthError(ValueError):
    """Fixed local refusal, never vault bytes/native exceptions or caller prose."""


def _request(
    lease: AcceptedConnection, payload: Mapping[str, object], verb: str, expected: str
) -> str:
    _native_runtime()
    lease.require_verb(verb)
    operation = payload.get("operation_id")
    if lease.uid != 0 or lease.pid <= 0:
        raise LocalHealthError("SBOX_LOCAL_ROOT_REFUSED")
    if (
        set(payload) != {"format", "operation_id"}
        or payload["format"] != expected
        or type(operation) is not str
        or _OPERATION.fullmatch(operation) is None
    ):
        raise LocalHealthError("SBOX_LOCAL_REQUEST_REFUSED")
    return operation


def _birth() -> int:
    raw = Path("/proc/self/stat").read_text(encoding="ascii")
    return int(raw[raw.rindex(")") + 2 :].split()[19])


class LocalStartHealth:
    """The same run's real vault/ledger/start selftest and actual live listeners."""

    def __init__(
        self,
        bound: BoundState,
        ledger: Ledger,
        clock: Clock,
        report: SelftestReport,
        listeners: Sequence[Listener],
    ) -> None:
        self._bound = bound
        self._ledger = ledger
        self._clock = clock
        self._report = report
        self._listeners = listeners
        self._approval = ApprovalKeyProducer(KeyManager(bound.vault, clock))
        self._initializing = threading.Lock()

    def health(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object]:
        operation = _request(lease, payload, "release.health", HEALTH_REQUEST)
        # The start selftest already ran before this run opened its listeners.
        # Reuse that same-run result; re-check the mutable real vault and compare ledger row 1
        # (read and hashed, no chain walk) with the binding genesis.
        if not self._report.ok:
            raise LocalHealthError("SBOX_START_SELFTEST_REFUSED")
        self._bound.vault.check()
        first = self._ledger.first_row()
        if first is None or first.sha256 != self._bound.binding.sbox_db_genesis_sha256:
            raise LocalHealthError("SBOX_START_GENESIS_REFUSED")
        facts = [listener.local_health() for listener in self._listeners]
        if {row["name"] for row in facts} != {"sbox.sock", "root.sock", "web.sock", "attest.sock"}:
            raise LocalHealthError("SBOX_START_LISTENERS_REFUSED")
        boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        if _BOOT.fullmatch(boot) is None:
            raise LocalHealthError("SBOX_START_BOOT_REFUSED")
        try:
            approval = self._approval.public_key().fingerprint_sha256
        except KeyNotFoundError:
            approval = None
        return {
            "format": HEALTH_RESULT,
            "operation_id": operation,
            "pid": os.getpid(),
            "start_ticks": _birth(),
            "boot_id": boot,
            "uids": list(os.getresuid()),
            "gids": list(os.getresgid()),
            "state_id": self._bound.binding.state_id,
            "genesis_sha256": first.sha256,
            "selftest_failures": list(self._report.failures),
            "selftest_notices": list(self._report.notices),
            "listeners": facts,
            "approval_sha256": approval,
            "observed_mono_ns": self._clock.monotonic_ns(),
        }

    def initialize_approval(
        self, lease: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object]:
        """Only explicit Root approval-key-init; never called by health/start/export."""
        operation = _request(lease, payload, "approval.initialize", APPROVAL_REQUEST)
        if not self._initializing.acquire(blocking=False):
            raise LocalHealthError("SBOX_APPROVAL_INIT_BUSY")
        try:
            self._bound.vault.check()
            created = False
            try:
                public = self._approval.public_key()
            except KeyNotFoundError:
                public = self._approval.create()
                created = True
            self._ledger.record(
                LedgerKind.SECURITY_EVENT,
                {
                    "component": "approval-key",
                    "operation": "explicit-init",
                    "operation_id": operation,
                    "created": created,
                    "fingerprint_sha256": public.fingerprint_sha256,
                },
            )
            return {
                "format": APPROVAL_RESULT,
                "operation_id": operation,
                "created": created,
                "fingerprint_sha256": public.fingerprint_sha256,
                "generation": public.generation,
            }
        finally:
            self._initializing.release()
