"""Linux component DATA with a real private vault/ledger, never Root slot approval.

The native negative controls use real kernel-admitted Root sockets while the test
process remains UID1000. Positive confirmed-slot/1010/default composition requires
the separate original Root reader and official native fixture; none is faked here.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.attestd.test_export import sample_archive
from tests.safebox.gate.test_admission import native_peer
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.attestd import export_owner as owner
from trader_safebox.attestd.export import ExportError
from trader_safebox.gate.admission import Admission
from trader_safebox.ledger import Ledger, LedgerKind
from trader_safebox.vault.errors import KeyNotFoundError
from trader_safebox.vault.keys import KeyManager

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

    from trader_safebox.gate.admission import AcceptedConnection

__all__ = ("world",)
_OPERATION = "a" * 32


def _input(sv: str = "fixture-1") -> owner.ConfirmedSlot:
    archive, manifest = sample_archive()
    return owner.ConfirmedSlot(sv, archive, manifest, hashlib.sha256(archive).hexdigest(), "c" * 64)


def _producer(world: World, *, create: bool = True) -> ApprovalKeyProducer:
    result = ApprovalKeyProducer(KeyManager(world.vault, world.clock))
    if create:
        result.create()
    return result


@contextmanager
def _ledger(world: World) -> Iterator[tuple[Ledger, Path]]:
    path = world.directory / "sbox.db"
    ledger = Ledger(path, clock=world.clock)
    try:
        ledger.record(LedgerKind.SBOX_START, {"boot_id": "component-data"})
        yield ledger, path
    finally:
        ledger.close()


def _result(
    ledger: Ledger,
    producer: ApprovalKeyProducer,
    path: Path,
    slot: owner.ConfirmedSlot | None = None,
) -> dict[str, object]:
    return owner._reserve_and_sign(
        ledger, producer, _input() if slot is None else slot, _OPERATION, database=path
    )


def test_real_ledger_commits_sequence_and_vault_signs_public_result(world: World) -> None:
    producer = _producer(world)
    before = (world.directory / "vault.tv1").read_bytes()
    with _ledger(world) as (ledger, path):
        result = _result(ledger, producer, path)
        assert set(result) == {
            "format",
            "operation_id",
            "confirmation_sha256",
            "statement",
            "signature_hex",
            "approval_pub_pem",
            "approval_sha256",
        }
        assert result["format"] == owner.RESULT_FORMAT
        statement = cast("str", result["statement"]).encode("ascii")
        assert json.loads(statement) == {
            "sv": "fixture-1",
            "bundle_sha256": _input().bundle_sha256,
            "seq": 2,
        }
        public = load_pem_public_key(cast("str", result["approval_pub_pem"]).encode("ascii"))
        assert isinstance(public, Ed25519PublicKey)
        public.verify(bytes.fromhex(cast("str", result["signature_hex"])), statement)
        assert ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED) == [
            (
                world.clock.now_utc_ns(),
                {
                    "operation_id": _OPERATION,
                    "sv": "fixture-1",
                    "bundle_sha256": _input().bundle_sha256,
                    "confirmation_sha256": "c" * 64,
                },
            )
        ]
        existing = Ledger(path, clock=world.clock, create=False)
        try:
            existing.verify()
            assert existing.rows(LedgerKind.SBOX_EXPORT_RESERVED) == ledger.rows(
                LedgerKind.SBOX_EXPORT_RESERVED
            )
        finally:
            existing.close()
    assert (world.directory / "vault.tv1").read_bytes() == before


def test_actual_reservation_failure_precedes_missing_key_without_creating_it(world: World) -> None:
    producer = _producer(world, create=False)
    before = (world.directory / "vault.tv1").read_bytes()
    with _ledger(world) as (ledger, path):
        with ledger.transaction() as transaction:
            transaction.change(
                "CREATE TRIGGER reject_export BEFORE INSERT ON ledger "
                "WHEN NEW.kind = 'SBOX_EXPORT_RESERVED' "
                "BEGIN SELECT RAISE(ABORT, 'component reservation refused'); END"
            )
        with pytest.raises(sqlite3.IntegrityError, match="component reservation refused"):
            _result(ledger, producer, path)
        assert not ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)
        ledger.verify()
    assert world.vault.names() == ()
    assert (world.directory / "vault.tv1").read_bytes() == before


def test_missing_key_preserves_durable_gap_and_never_creates_on_sign(world: World) -> None:
    producer = _producer(world, create=False)
    before = (world.directory / "vault.tv1").read_bytes()
    with _ledger(world) as (ledger, path):
        with pytest.raises(KeyNotFoundError):
            _result(ledger, producer, path)
        assert len(ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)) == 1
        assert world.vault.names() == ()
        assert (world.directory / "vault.tv1").read_bytes() == before
        # Explicit isolated test initialization, never the normal producer path.
        producer.create()
        result = _result(ledger, producer, path)
        assert json.loads(cast("str", result["statement"]))["seq"] == 3


def test_archive_validation_failure_keeps_gap_and_publishes_nothing(world: World) -> None:
    producer = _producer(world)
    slot = replace(_input(), archive=b"invalid USTAR")
    before = (world.directory / "vault.tv1").read_bytes()
    with _ledger(world) as (ledger, path):
        with pytest.raises(ExportError):
            _result(ledger, producer, path, slot)
        assert len(ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)) == 1
        result = _result(ledger, producer, path)
        assert json.loads(cast("str", result["statement"]))["seq"] == 3
    assert (world.directory / "vault.tv1").read_bytes() == before
    assert not (world.directory / "statement.json").exists()


@pytest.mark.parametrize("sv", ["", "../unconfirmed", "a" * 65])
def test_invalid_public_identity_refuses_before_reservation(world: World, sv: str) -> None:
    producer = _producer(world)
    with _ledger(world) as (ledger, path):
        with pytest.raises(owner.ExportOwnerError) as _refusal_174:
            _result(ledger, producer, path, _input(sv))
        assert (type(_refusal_174.value), _refusal_174.value.args) == (
            owner.ExportOwnerError,
            ("EXPORT_INPUT_REFUSED",),
        )
        assert not ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)


def test_parent_return_uses_higher_sequence_and_preserves_prior_record(world: World) -> None:
    producer = _producer(world)
    with _ledger(world) as (ledger, path):
        first = _result(ledger, producer, path, _input("parent"))
        child = _result(ledger, producer, path, _input("child"))
        parent = _result(ledger, producer, path, _input("parent"))
        assert [
            json.loads(cast("str", row["statement"]))["seq"] for row in (first, child, parent)
        ] == [2, 3, 4]
        assert [row[1]["sv"] for row in ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)] == [
            "parent",
            "child",
            "parent",
        ]


def test_reserved_gap_survives_actual_ledger_close_and_existing_only_reopen(world: World) -> None:
    producer = _producer(world)
    with _ledger(world) as (ledger, path), pytest.raises(ExportError):
        _result(ledger, producer, path, replace(_input(), archive=b"invalid archive"))
    reopened = Ledger(path, clock=world.clock, create=False)
    try:
        result = _result(reopened, producer, path)
        assert json.loads(cast("str", result["statement"]))["seq"] == 3
        assert len(reopened.rows(LedgerKind.SBOX_EXPORT_RESERVED)) == 2
    finally:
        reopened.close()


@pytest.mark.parametrize(
    "payload",
    [
        {"format": owner.REQUEST_FORMAT, "operation_id": True},
        {"format": owner.REQUEST_FORMAT, "operation_id": "b" * 31},
        {"format": owner.REQUEST_FORMAT, "operation_id": _OPERATION, "approved": True},
        {"format": "other", "operation_id": _OPERATION},
    ],
)
def test_external_request_has_only_closed_correlation_fields(payload: dict[str, object]) -> None:
    with pytest.raises(owner.ExportOwnerError) as _refusal_218:
        owner._operation(payload)
    assert (type(_refusal_218.value), _refusal_218.value.args) == (
        owner.ExportOwnerError,
        ("EXPORT_REQUEST_REFUSED",),
    )


class _HeldData:
    """Context mechanics DATA, never a production confirmed-slot validator."""

    def __init__(self, *, fail_exit: bool = False) -> None:
        self.calls = 0
        self.fail_exit = fail_exit

    @contextmanager
    def confirmed(
        self,
        lease: AcceptedConnection,  # noqa: ARG002 -- Protocol; DATA-only context tests below.
        payload: Mapping[str, object],  # noqa: ARG002
        descriptors: tuple[int, ...],  # noqa: ARG002
    ) -> Iterator[owner.ConfirmedSlot]:
        self.calls += 1
        try:
            yield _input()
        finally:
            if self.fail_exit:
                raise OSError("component held-descriptor retirement failed")


def test_actual_operation_lock_refuses_another_job_and_releases_after_failure(world: World) -> None:
    with _ledger(world) as (ledger, _path):
        component = owner.ExportOwner(ledger, _producer(world))
        with (
            component._job(),
            pytest.raises(owner.ExportOwnerError) as _refusal_249,
            component._job(),
        ):
            pytest.fail("a second operation entered the actual held lock")
        assert (type(_refusal_249.value), _refusal_249.value.args) == (
            owner.ExportOwnerError,
            ("EXPORT_BUSY",),
        )
        with component._job():
            assert not ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)


def test_held_input_cleanup_failure_preserves_the_original_error(world: World) -> None:
    with _ledger(world) as (ledger, _path):
        component = owner.ExportOwner(
            ledger, _producer(world), confirmation=_HeldData(fail_exit=True)
        )
        primary = owner.ExportOwnerError("component primary failure")
        with (
            pytest.raises(owner.ExportOwnerError) as raised,
            component._confirmed(cast("AcceptedConnection", None), {}, ()),
        ):
            raise primary
        assert raised.value is primary
        assert raised.value.__notes__ == ["EXPORT_CONFIRMATION_RETIREMENT_FAILED"]


def test_held_input_recheck_failure_withholds_reply_after_durable_reservation(world: World) -> None:
    with _ledger(world) as (ledger, path):
        producer = _producer(world)
        component = owner.ExportOwner(ledger, producer, confirmation=_HeldData(fail_exit=True))

        def complete_data_job() -> dict[str, object]:
            with component._confirmed(cast("AcceptedConnection", None), {}, ()) as slot:
                return _result(ledger, producer, path, slot)

        with pytest.raises(OSError, match="component held-descriptor retirement failed"):
            complete_data_job()
        assert len(ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)) == 1


def test_default_missing_root_reader_cannot_sign_even_for_real_root_socket(world: World) -> None:
    with _ledger(world) as (ledger, _path):
        component = owner.ExportOwner(ledger, _producer(world))
        pool = Admission("root.sock", peer_auth="uid")
        with native_peer(0) as (raw, pid), pool.accept(raw) as lease:
            assert (lease.uid, lease.pid) == (0, pid)
            with pytest.raises(owner.ExportOwnerError) as _refusal_292:
                component.handle(
                    lease, {"format": owner.REQUEST_FORMAT, "operation_id": _OPERATION}, ()
                )
            assert (type(_refusal_292.value), _refusal_292.value.args) == (
                owner.ExportOwnerError,
                ("EXPORT_CONFIRMATION_OWNER_UNAVAILABLE",),
            )
        assert not ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)


def test_real_root_peer_cannot_make_uid1000_the_native_safebox_signer(world: World) -> None:
    assert os.getresuid() == (1000, 1000, 1000)
    reader = _HeldData()
    with _ledger(world) as (ledger, _path):
        component = owner.ExportOwner(ledger, _producer(world), confirmation=reader)
        pool = Admission("root.sock", peer_auth="uid")
        with (
            native_peer(0) as (raw, _pid),
            pool.accept(raw) as lease,
            pytest.raises(owner.ExportOwnerError) as _refusal_310,
        ):
            component.handle(
                lease, {"format": owner.REQUEST_FORMAT, "operation_id": _OPERATION}, ()
            )
        assert (type(_refusal_310.value), _refusal_310.value.args) == (
            owner.ExportOwnerError,
            ("EXPORT_NATIVE_PROCESS_REFUSED",),
        )
        assert reader.calls == 0
        assert not ledger.rows(LedgerKind.SBOX_EXPORT_RESERVED)
