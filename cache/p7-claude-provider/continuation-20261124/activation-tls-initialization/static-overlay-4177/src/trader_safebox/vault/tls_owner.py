"""Explicit native Root TLS bootstrap on the existing root.sock, never normal start.

The framing owner must compose the single vault/tls.initialize descriptor case.
Only public CSR/certificates cross this boundary. The CA private key stays in
tls_ca; the independent Root server key is never delivered to this process.
"""

from __future__ import annotations

import os
import threading
from typing import TYPE_CHECKING, Final

from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.vault.filekeys import derive_intake
from trader_safebox.vault.import_legacy import ImportRefusedError, _native_runtime
from trader_safebox.vault.init_owner import (
    ROOT_UID,
    SBOX_UID,
    TARGET,
    held_metadata,
    verify_bound_state,
)
from trader_safebox.vault.tls_ca import TlsCa, TlsCaError, TlsCertificates, TlsInitRequest

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader_safebox.vault.clock import Clock
    from trader_safebox.vault.vaultkey import KeyIntake

REQUEST_FORMAT: Final = "trader.sbweb-tls-init-request.v1"
RESULT_FORMAT: Final = "trader.sbweb-tls-init-result.v1"
OPERATION: Final = "tls.initialize"


def decode_request(payload: Mapping[str, object]) -> TlsInitRequest:
    """Closed public DATA codec; authorization is the native lease and held FDs."""
    if (
        set(payload) != {"format", "operation", "state_id", "intent_sha256", "csr_pem"}
        or payload["format"] != REQUEST_FORMAT
        or payload["operation"] != OPERATION
        or type(payload["state_id"]) is not str
        or type(payload["intent_sha256"]) is not str
        or type(payload["csr_pem"]) is not str
    ):
        raise TlsCaError("TLS_INIT_REQUEST")
    return TlsInitRequest(payload["state_id"], payload["intent_sha256"], payload["csr_pem"])


def encode_result(request: TlsInitRequest, result: TlsCertificates) -> Mapping[str, object]:
    """Public correlation receipt only, never READY or an activation/slot result."""
    return {
        "format": RESULT_FORMAT,
        "result": "PROVISIONED",
        "state_id": request.state_id,
        "intent_sha256": request.intent_sha256,
        "csr_sha256": result.csr_sha256,
        "ca_pem": result.ca_pem,
        "certificate_pem": result.certificate_pem,
        "ca_sha256": result.ca_sha256,
        "certificate_sha256": result.certificate_sha256,
        "not_after_ns": result.not_after_ns,
        "vault_generation": result.vault_generation,
    }


class TlsInitOwner:
    """Retained bootstrap intake; one actual TLS initialization at a time."""

    def __init__(self, intake: KeyIntake, clock: Clock) -> None:
        self._intake: KeyIntake | None = intake
        self._clock = clock
        self._state = threading.Condition()
        self._jobs: set[threading.Thread] = set()
        self._closed = False

    def close(self) -> None:
        with self._state:
            if threading.current_thread() in self._jobs:
                raise TlsCaError("TLS_INIT_OWNER_SELF_CLOSE")
            self._closed = True
            while self._jobs:
                self._state.wait()
            self._intake = None

    def handle(
        self, lease: AcceptedConnection, payload: Mapping[str, object], descriptors: tuple[int, ...]
    ) -> Mapping[str, object]:
        thread = threading.current_thread()
        with self._state:
            if self._closed or self._intake is None or self._jobs:
                raise TlsCaError("TLS_INIT_OWNER_UNAVAILABLE")
            self._jobs.add(thread)
            intake = self._intake
        keys = None
        try:
            if not isinstance(lease, AcceptedConnection):
                raise TlsCaError("TLS_INIT_NATIVE_LEASE")
            try:
                _native_runtime()
            except ImportRefusedError:
                raise TlsCaError("TLS_INIT_NATIVE_PROCESS") from None
            lease.require_verb("vault")
            if lease.uid != ROOT_UID or lease.pid <= 0 or os.getresuid() != (SBOX_UID,) * 3:
                raise TlsCaError("TLS_INIT_NATIVE_OWNER")
            request = decode_request(payload)
            held = held_metadata(descriptors)
            if (
                held.intent.state_id != request.state_id
                or held.intent_sha256 != request.intent_sha256
            ):
                raise TlsCaError("TLS_INIT_INTENT")
            keys = derive_intake(intake)
            bound = verify_bound_state(
                descriptors, keys, state=TARGET, uid=SBOX_UID, clock=self._clock
            )
            result = TlsCa(bound.vault, self._clock).initialize(request)
            # Root retains/rechecks its own three descriptors through publication.
            held_after = held_metadata(descriptors)
            if held_after != held:
                raise TlsCaError("TLS_INIT_METADATA_CHANGED")
            return encode_result(request, result)
        finally:
            keys = None
            del intake
            with self._state:
                self._jobs.remove(thread)
                self._state.notify_all()
