"""Original step-8 export job, after the Root slot owner confirmed local startup.

This component supplies neither that missing Root slot owner nor an approval flag.
Production composition must install its concrete ConfirmedSlotReader. The default
has no reader and refuses. Only public bytes leave the existing vault signer.
Root remains the publication writer; this module grants UID1010 no shared write.
"""

from __future__ import annotations

import re
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, Protocol, cast

from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.attestd.export import (
    MAX_ARCHIVE_BYTES,
    MAX_MANIFEST_BYTES,
    MAX_SEQUENCE,
    canonical_statement,
    create_signed_export,
)
from trader_safebox.vault.import_legacy import ImportRefusedError, _native_runtime
from trader_safebox.vault.keys import KeyManager

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from contextlib import AbstractContextManager
    from pathlib import Path

    from trader_safebox.gate.admission import AcceptedConnection
    from trader_safebox.ledger import Ledger
    from trader_safebox.vault.clock import Clock
    from trader_safebox.vault.init_owner import BoundState

REQUEST_FORMAT: Final = "trader.sbox.export-request.v1"
RESULT_FORMAT: Final = "trader.sbox.export-result.v1"
VERB: Final = "release.export"
RESERVATION_KIND: Final = "SBOX_EXPORT_RESERVED"
_OPERATION: Final = re.compile(r"[0-9a-f]{32}")
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_VERSION: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_DESCRIPTORS: Final = 3
_UNWIRED_EXIT: Final = 78


class ExportOwnerError(ValueError):
    """Fixed data-free refusal; durable reserved sequences are never rolled back later."""


@dataclass(frozen=True, slots=True)
class ConfirmedSlot:
    """Immutable public input DATA, never approval through construction.

    The concrete Root reader alone verifies actual confirmed STATE/local health,
    approved installed source, archive/MANIFEST binding and held FD custody. It
    yields these copied bytes only while that real slot operation stays owned.
    bundle_sha256 is the Root-confirmed archive digest, not a caller's pin.
    """

    sv: str
    archive: bytes = field(repr=False)
    manifest: bytes = field(repr=False)
    bundle_sha256: str
    confirmation_sha256: str


class ConfirmedSlotReader(Protocol):
    """Required separate Root-owned production port; no implementation exists here.

    Inspect the actual admitted Root lease and the three read-only public FDs at
    the fixed private paths (confirmed STATE, installed archive, MANIFEST). Bind
    the immutable copies to the approved confirmed slot; reject pending/failed
    startup, arbitrary archive/source and mismatched custody before yielding.
    Recheck its retained actual slot/operation at exit. A bool or caller-created
    ConfirmedSlot cannot replace this producer. It must not publish or read keys.
    """

    def confirmed(
        self,
        lease: AcceptedConnection,
        payload: Mapping[str, object],
        descriptors: tuple[int, ...],
    ) -> AbstractContextManager[ConfirmedSlot]: ...


def _operation(payload: Mapping[str, object]) -> str:
    operation = payload.get("operation_id")
    if (
        set(payload) != {"format", "operation_id"}
        or payload["format"] != REQUEST_FORMAT
        or type(operation) is not str
        or _OPERATION.fullmatch(operation) is None
    ):
        raise ExportOwnerError("EXPORT_REQUEST_REFUSED")
    return operation


def _bounded(slot: ConfirmedSlot) -> None:
    if (
        type(slot.sv) is not str
        or _VERSION.fullmatch(slot.sv) is None
        or type(slot.archive) is not bytes
        or not 0 < len(slot.archive) <= MAX_ARCHIVE_BYTES
        or type(slot.manifest) is not bytes
        or not 0 < len(slot.manifest) <= MAX_MANIFEST_BYTES
        or type(slot.bundle_sha256) is not str
        or _DIGEST.fullmatch(slot.bundle_sha256) is None
        or type(slot.confirmation_sha256) is not str
        or _DIGEST.fullmatch(slot.confirmation_sha256) is None
    ):
        raise ExportOwnerError("EXPORT_INPUT_REFUSED")


def _reserve_and_sign(
    ledger: Ledger,
    producer: ApprovalKeyProducer,
    slot: ConfirmedSlot,
    operation: str,
    *,
    database: Path,
) -> dict[str, object]:
    """Component seam over real ledger/vault; never a production admission entry.

    The original combined validator/signer needs its seq before it validates the
    archive. Reserve once, then invoke it once. A later validation/key/signature
    failure leaves a durable gap and no result; no duplicate archive validation or
    automatic key creation is added to predict that failure.
    """
    _bounded(slot)
    with ledger.transaction(database=database) as transaction:
        prior = transaction.rows("SELECT seq FROM ledger ORDER BY seq DESC LIMIT 1")
        if prior and cast("int", prior[0][0]) >= MAX_SEQUENCE:
            raise ExportOwnerError("EXPORT_SEQUENCE_EXHAUSTED")
        sequence = transaction.record(
            RESERVATION_KIND,
            {
                "operation_id": operation,
                "sv": slot.sv,
                "bundle_sha256": slot.bundle_sha256,
                "confirmation_sha256": slot.confirmation_sha256,
            },
        )
    # COMMIT returned before any signature is requested. Its uncertainty propagates.
    signed = create_signed_export(
        slot.archive, slot.manifest, sv=slot.sv, sequence=sequence, producer=producer
    )
    # Compare the physical archive's signed digest to the separate Root-confirmed
    # input, not a claimed flag or a digest inferred from a version string.
    if signed.statement != canonical_statement(slot.sv, slot.bundle_sha256, sequence):
        raise ExportOwnerError("EXPORT_CONFIRMED_ARCHIVE_DIFFERS")
    return {
        "format": RESULT_FORMAT,
        "operation_id": operation,
        "confirmation_sha256": slot.confirmation_sha256,
        "statement": signed.statement.decode("ascii"),
        "signature_hex": signed.signature.hex(),
        "approval_pub_pem": signed.public_key_pem.decode("ascii"),
        "approval_sha256": signed.fingerprint.decode("ascii").removesuffix("\n"),
    }


class ExportOwner:
    """One actual SafeBox export operation; owns no socket, key bytes or received FD."""

    def __init__(
        self,
        ledger: Ledger,
        producer: ApprovalKeyProducer,
        *,
        confirmation: ConfirmedSlotReader | None = None,
    ) -> None:
        self._ledger = ledger
        self._producer = producer
        self._confirmation = confirmation
        self._operation = threading.Lock()

    @classmethod
    def from_bound_state(
        cls,
        bound: BoundState,
        ledger: Ledger,
        clock: Clock,
        *,
        confirmation: ConfirmedSlotReader | None = None,
    ) -> ExportOwner:
        """Called by the original bound SafeBox composition, never a remote constructor."""
        return cls(
            ledger,
            ApprovalKeyProducer(KeyManager(bound.vault, clock)),
            confirmation=confirmation,
        )

    @contextmanager
    def _job(self) -> Iterator[None]:
        if not self._operation.acquire(blocking=False):
            raise ExportOwnerError("EXPORT_BUSY")
        try:
            yield
        finally:
            self._operation.release()

    @contextmanager
    def _confirmed(
        self,
        lease: AcceptedConnection,
        payload: Mapping[str, object],
        descriptors: tuple[int, ...],
    ) -> Iterator[ConfirmedSlot]:
        if self._confirmation is None:
            raise ExportOwnerError("EXPORT_CONFIRMATION_OWNER_UNAVAILABLE")
        retained = self._confirmation.confirmed(lease, payload, descriptors)
        slot = retained.__enter__()
        try:
            yield slot
        except BaseException as primary:
            try:
                retained.__exit__(type(primary), primary, primary.__traceback__)
            except BaseException:  # noqa: BLE001 -- Preserve the first failure through actual cleanup/cancellation.
                primary.add_note("EXPORT_CONFIRMATION_RETIREMENT_FAILED")
            raise
        else:
            retained.__exit__(None, None, None)

    def handle(
        self, lease: AcceptedConnection, payload: Mapping[str, object], descriptors: tuple[int, ...]
    ) -> Mapping[str, object]:
        """Only the actual native root.sock lease and configured Root reader may enter."""
        if self._confirmation is None:
            raise ExportOwnerError("EXPORT_CONFIRMATION_OWNER_UNAVAILABLE")
        try:
            _native_runtime()
        except ImportRefusedError:
            raise ExportOwnerError("EXPORT_NATIVE_PROCESS_REFUSED") from None
        lease.require_verb(VERB)
        if lease.uid != 0 or lease.pid <= 0:
            raise ExportOwnerError("EXPORT_ROOT_PEER_REFUSED")
        operation = _operation(payload)
        if len(descriptors) != _DESCRIPTORS or len(set(descriptors)) != _DESCRIPTORS:
            raise ExportOwnerError("EXPORT_DESCRIPTORS_REFUSED")
        with self._job(), self._confirmed(lease, payload, descriptors) as slot:
            from trader_safebox.vault.init_owner import (  # noqa: PLC0415 - fixed original production layout.
                LEDGER_NAME,
                TARGET,
            )

            return _reserve_and_sign(
                self._ledger, self._producer, slot, operation, database=TARGET / LEDGER_NAME
            )


def main() -> int:
    """No standalone signing/publication route; the original owners are required."""
    return _UNWIRED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
