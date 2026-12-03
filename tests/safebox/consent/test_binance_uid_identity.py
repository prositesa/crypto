"""Actual native signer/TLS UID observation and original Book continuity controls.

The explicit baselines below are declared component DATA. They prove no native
HUMAN ingress, activation, financial operation, router timing or phase acceptance.
No production account, key, transport or provider is used.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING
from urllib.parse import parse_qsl

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from tests.safebox.gate.fakes import FakeClock, known_clocks
from tests.safebox.gate.loopback import Certs, HttpsFake, Seen
from tests.safebox.gate.test_candidate_key_io import WAIT_NS, certs, composed_io
from tests.safebox.guard.test_shell import World as ShellWorld
from tests.safebox.guard.test_shell import world as shell_world
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.consent.permissions import (
    BINANCE_RISKY,
    NORMAL_NS,
    Outcome,
    PermissionBook,
    classify,
)
from trader_safebox.gate.senders import VaultKeys
from trader_safebox.guard.shell import (
    BINANCE_UID_READ,
    PERMISSION_READS,
    ReadAnswer,
    ReadRow,
    SignedGuardReader,
    _signed_binance_uid,
    corrected_clock,
)
from trader_safebox.vault.keys import HmacSigningKey, KeyManager, SigningKey
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_safebox.gate.venueio import VenueIo

__all__ = ("certs", "world")
BN = Venue.BINANCE
KEY_ID = "A" * 64
UID = 12345
HMAC_MATERIAL = b"DECLARED_SYNTHETIC_BINANCE_HMAC_UID_VECTOR"


def permission_body(*, on: bool = False) -> bytes:
    row: dict[str, object] = dict.fromkeys(BINANCE_RISKY, False)
    row.update(
        {
            "enableReading": True,
            "enableFutures": True,
            "enableFixReadOnly": False,
            "ipRestrict": True,
        }
    )
    row["enableWithdrawals"] = on
    return json.dumps(row).encode()


class CopyReader:
    """Delegate every actual request and copy valid response DATA without an origin fence."""

    def __init__(self, original: SignedGuardReader) -> None:
        self.original = original
        self.rows: list[str] = []

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None:
        self.rows.append(row.path)
        answer = self.original.read(venue, row)
        return None if answer is None else replace(answer)


@dataclass
class UidCase:
    manager: KeyManager
    keys: VaultKeys
    clock: FakeClock
    io: VenueIo
    signed: SignedGuardReader
    copied: CopyReader
    shell: ShellWorld
    paths: list[str]
    hmac_material: bytes | None = None
    uid_body: bytes = b'{"uid":12345}'
    expiry_advance_ns: int = 0

    def poll(self) -> None:
        # Original cadence and corrected-clock constructors, not a new periodic worker.
        self.clock.advance(NORMAL_NS)
        clocks = known_clocks(self.clock)
        self.signed._clocks = clocks
        self.shell.shell.runtime._clock = corrected_clock(self.clock, clocks)
        self.shell.shell._permissions(BN, self.shell.shell.now_ns())

    def rotate(self) -> None:
        # The original create API refuses an existing active pair. This component
        # uses its genuine native staged DATA replacement, with no HUMAN claim.
        self.manager.generate("binance", staged=True)
        self.manager.set_api_key_id("binance", KEY_ID, staged=True)
        self.manager.activate_next("binance", expected_generation=self.manager.generation())
        self.keys.drop(BN)


@contextmanager
def uid_case(  # noqa: C901, PLR0915 -- One actual native signer/TLS/resource-retirement lifetime.
    world: World, certs: Certs, *, hmac_material: bytes | None = None
) -> Iterator[UidCase]:
    manager = KeyManager(world.vault, world.clock)
    if hmac_material is None:
        manager.generate("binance")
        manager.set_api_key_id("binance", KEY_ID)
    else:
        # Original native slot names and loader, not a manually granted key source.
        world.store("key_binance_keyid", KEY_ID.encode())
        world.store("key_binance_secret", hmac_material)
    keys = VaultKeys(manager)
    clock = FakeClock()
    paths: list[str] = []
    actual: UidCase | None = None

    def response(seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
        assert actual is not None
        assert seen.method == "GET"
        assert seen.header("X-MBX-APIKEY") == KEY_ID
        payload, signature = seen.query.rsplit("&signature=", 1)
        decoded = dict(parse_qsl("s=" + signature))["s"]
        if actual.hmac_material is None:
            public = load_pem_public_key(manager.public_key("binance").public_key_pem.encode())
            assert isinstance(public, Ed25519PublicKey)
            public.verify(base64.b64decode(decoded, validate=True), payload.encode())
        else:
            # This is the actual request signature, never an identity/credential fingerprint.
            expected = hmac.new(actual.hmac_material, payload.encode(), hashlib.sha256).hexdigest()
            assert hmac.compare_digest(decoded, expected)
        paths.append(seen.path)
        if seen.path == "/sapi/v1/account/apiRestrictions":
            return 200, [], permission_body()
        assert seen.path == "/api/v3/account"
        if actual.expiry_advance_ns:
            clock.advance(actual.expiry_advance_ns)
        return 200, [], actual.uid_body

    server = HttpsFake(certs, response)
    io: VenueIo | None = None
    primary: BaseException | None = None
    try:
        io = composed_io(keys, certs, ports={"api.binance.com": server.port}, clock=clock)
        clocks = known_clocks(clock)
        signed = SignedGuardReader(
            reader=io.reader,
            clocks=clocks,
            weights=io._weights,
            clock=clock,
        )
        copied = CopyReader(signed)
        shell = shell_world()
        shell.shell.runtime._clock = corrected_clock(clock, clocks)
        shell.shell.runtime.permissions = PermissionBook.boot({BN: True}, shell.shell.now_ns())
        shell.shell.reader = copied
        actual = UidCase(
            manager, keys, clock, io, signed, copied, shell, paths, hmac_material=hmac_material
        )
        yield actual
    except BaseException as error:  # noqa: BLE001 -- Retain the actual subject error through cleanup.
        primary = error
    finally:
        errors: list[BaseException] = []
        drained = io is None
        if io is not None:
            try:
                io.stop()
                drained = True
            except BaseException as error:  # noqa: BLE001 -- Key owners stay retained after failed physical drain.
                errors.append(error)
        if drained:
            try:
                keys.drop(BN)
            except BaseException as error:  # noqa: BLE001 -- Preserve the original key retirement error.
                errors.append(error)
        try:
            server.stop()
        except BaseException as error:  # noqa: BLE001 -- The loopback server retires independently.
            errors.append(error)
        if errors:
            group = BaseExceptionGroup(
                "UID component and actual retirement",
                ([primary] if primary is not None else []) + errors,
            )
            setattr(group, "_uid_component_owners", (io, keys, server, actual))  # noqa: B010 -- Exception retains actual owners outside its static type.
            raise group from None
        if primary is not None:
            raise primary


def test_native_signed_reader_passes_same_actual_holder_metadata_and_valid_copy(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs) as n:
        row = PERMISSION_READS[BN]
        assert row is not None
        answer = n.copied.read(BN, row)
        assert answer is not None
        holder = n.keys.key(BN)
        assert isinstance(holder, SigningKey)
        assert answer.signing_source is holder
        assert answer.signing_load_generation == holder.load_generation
        assert answer.signing_fingerprint_sha256 == holder.fingerprint_sha256
        assert replace(answer, signing_source=None, signing_load_generation=None) == answer
        assert "signing_source" not in repr(answer)
        assert n.paths == ["/sapi/v1/account/apiRestrictions"]


def test_active_uid_cache_reuses_only_unchanged_native_resource_and_reload_is_fresh(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs) as n:
        book = n.shell.shell.runtime.permissions
        n.poll()
        assert book.baseline_identity(BN) is None
        assert not book.approved(BN)
        assert book.observed_identity(BN, n.shell.shell.now_ns()) == f"account:{UID}"
        generation = n.manager.generation()
        first = n.keys.key(BN)
        assert isinstance(first, SigningKey)
        first_generation, first_fingerprint = first.load_generation, first.fingerprint_sha256
        n.poll()
        assert n.paths.count("/api/v3/account") == 1
        n.keys.drop(BN)
        n.poll()
        loaded = n.keys.key(BN)
        assert isinstance(loaded, SigningKey)
        assert loaded is not first
        assert n.manager.generation() == generation
        assert loaded.load_generation == first_generation
        assert loaded.fingerprint_sha256 == first_fingerprint
        assert n.paths.count("/api/v3/account") == 2
        n.poll()
        assert n.paths.count("/api/v3/account") == 2
        assert book.baseline_identity(BN) is None


def test_actual_new_key_same_uid_preserves_declared_original_account_baseline(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs) as n:
        book = n.shell.shell.runtime.permissions
        book.baseline(BN, f"account:{UID}")  # Declared unit DATA, no native HUMAN claim.
        n.poll()
        assert book.approved(BN)
        previous = n.keys.key(BN)
        assert isinstance(previous, SigningKey)
        previous_fingerprint = previous.fingerprint_sha256
        n.rotate()
        n.poll()
        current = n.keys.key(BN)
        assert isinstance(current, SigningKey)
        assert current.fingerprint_sha256 != previous_fingerprint
        assert book.approved(BN)
        assert book.baseline_identity(BN) == f"account:{UID}"
        assert n.paths.count("/api/v3/account") == 2


def test_explicit_same_spki_alternative_remains_unchanged_when_uid_is_observed(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs) as n:
        holder = n.keys.key(BN)
        assert isinstance(holder, SigningKey)
        identity = "key:sha256:" + holder.fingerprint_sha256
        book = n.shell.shell.runtime.permissions
        book.baseline(BN, identity)  # Original explicit alternative, not a UID auto-baseline.
        n.poll()
        n.poll()
        assert book.baseline_identity(BN) == identity
        assert book.observed_identity(BN, n.shell.shell.now_ns()) == identity
        assert book.approved(BN)
        assert n.paths.count("/api/v3/account") == 1


def test_candidate_full_operations_always_read_fresh_uid_despite_active_cache(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs) as n:
        n.poll()
        for expected in (2, 3):
            result = n.shell.shell.check_key_candidate(
                BN, n.copied, clock=n.clock, deadline_ns=n.clock.monotonic_ns() + WAIT_NS
            )
            assert result.permission is not None
            assert result.permission.fingerprint == f"account:{UID}"
            assert n.paths.count("/api/v3/account") == expected
            assert "OWNERSHIP_UNAVAILABLE" in result.problems  # No whole-check acceptance claim.


def test_changed_uid_with_same_signer_is_seen_by_fresh_operation_without_baseline_write(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs) as n:
        book = n.shell.shell.runtime.permissions
        book.baseline(BN, f"account:{UID}")
        n.poll()
        source = n.keys.key(BN)
        n.uid_body = b'{"uid":54321}'
        result = n.shell.shell.check_key_candidate(
            BN, n.copied, clock=n.clock, deadline_ns=n.clock.monotonic_ns() + WAIT_NS
        )
        assert result.permission is not None
        assert result.permission.fingerprint == "account:54321"
        assert n.keys.key(BN) is source
        assert book.baseline_identity(BN) == f"account:{UID}"


@pytest.mark.parametrize(
    "body",
    [
        b"{}",
        b'{"uid":true}',
        b'{"uid":0}',
        b'{"uid":-1}',
        b'{"uid":"12345"}',
        b'{"uid":1.5}',
        b'{"uid":9223372036854775808}',
        b'{"uid":12345,"uid":54321}',
        b'{"uid":NaN}',
        b'{"uid":12345,"code":-2015}',
    ],
)
def test_uid_external_body_refusal_never_alters_original_permission_flags(body: bytes) -> None:
    fingerprint = "a" * 64
    original = ReadAnswer(200, permission_body(on=True), signing_fingerprint_sha256=fingerprint)
    read = classify(BN, original.status, original.body, key_fingerprint_sha256=fingerprint)
    assert read.outcome is Outcome.ON
    answer = ReadAnswer(200, body, signing_fingerprint_sha256=fingerprint)
    assert _signed_binance_uid(read, original, answer) is None
    assert read.outcome is Outcome.ON


def test_fresh_uid_data_requires_matching_actual_public_spki_not_resource_origin() -> None:
    fingerprint = "a" * 64
    original = ReadAnswer(200, permission_body(), signing_fingerprint_sha256=fingerprint)
    read = classify(BN, 200, original.body, key_fingerprint_sha256=fingerprint)
    # Native resource metadata is optional DATA here; it never supplies authority.
    answer = ReadAnswer(200, b'{"uid":12345}', signing_fingerprint_sha256=fingerprint)
    bound = _signed_binance_uid(read, replace(original), replace(answer))
    assert bound is not None
    assert bound.fingerprint == f"account:{UID}"
    assert bound.outcome is read.outcome
    assert bound.ip_bound is read.ip_bound
    assert (
        _signed_binance_uid(read, original, replace(answer, signing_fingerprint_sha256="b" * 64))
        is None
    )


def test_uid_late_response_cannot_outlive_original_full_check_deadline(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs) as n:
        n.expiry_advance_ns = WAIT_NS
        result = n.shell.shell.check_key_candidate(
            BN, n.copied, clock=n.clock, deadline_ns=n.clock.monotonic_ns() + WAIT_NS
        )
        assert result.permission is not None
        assert result.permission.fingerprint is None
        assert "CHECK_DEADLINE" in result.problems
        permission_row = PERMISSION_READS[BN]
        assert permission_row is not None
        assert n.copied.rows == [permission_row.path, BINANCE_UID_READ.path]


def test_account_baseline_missing_uid_is_hold_and_handoff_drops_obsolete_cache(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs) as n:
        book = n.shell.shell.runtime.permissions
        book.baseline(BN, f"account:{UID}")
        n.poll()
        n.keys.drop(BN)
        n.uid_body = b"{}"
        n.poll()
        assert book.observed_identity(BN, n.shell.shell.now_ns()) is None
        assert not book.approved(BN)
        assert book.baseline_identity(BN) == f"account:{UID}"
        n.uid_body = b'{"uid":12345}'
        n.poll()
        holder = n.keys.key(BN)
        assert isinstance(holder, SigningKey)
        cached = book.cached_account_uid(
            BN,
            source=holder,
            generation=holder.load_generation,
            signing_fingerprint=holder.fingerprint_sha256,
        )
        assert cached == f"account:{UID}"
        book.begin_activation(BN, n.shell.shell.now_ns())
        book.end_activation(BN, n.shell.shell.now_ns())
        assert (
            book.cached_account_uid(
                BN,
                source=holder,
                generation=holder.load_generation,
                signing_fingerprint=holder.fingerprint_sha256,
            )
            is None
        )


@pytest.mark.parametrize(
    ("code", "accepted"),
    [
        (False, False),
        (True, False),
        ("0", False),
        (0.0, False),
        (None, False),
        (1, False),
        (-1, False),
        (0, True),
    ],
)
def test_actual_signed_tls_uid_code_uses_native_integer_success_only(
    world: World, certs: Certs, code: object, accepted: bool
) -> None:
    with uid_case(world, certs) as n:
        n.uid_body = json.dumps({"uid": UID, "code": code}).encode()
        result = n.shell.shell.check_key_candidate(
            BN, n.copied, clock=n.clock, deadline_ns=n.clock.monotonic_ns() + WAIT_NS
        )
        assert result.permission is not None
        assert result.permission.outcome is Outcome.OFF
        assert result.permission.ip_bound
        expected = f"account:{UID}" if accepted else None
        assert result.permission.fingerprint == expected
        assert ("ACCOUNT_IDENTITY_UNPROVEN" in result.problems) is (not accepted)
        assert n.paths.count("/api/v3/account") == 1


def test_actual_native_hmac_without_spki_binds_copied_signed_uid_data(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs, hmac_material=HMAC_MATERIAL) as n:
        row = PERMISSION_READS[BN]
        assert row is not None
        permission = n.copied.read(BN, row)
        uid_answer = n.copied.read(BN, BINANCE_UID_READ)
        assert permission is not None
        assert uid_answer is not None
        holder = n.keys.key(BN)
        assert isinstance(holder, HmacSigningKey)
        generation = holder.load_generation
        assert type(generation) is int
        assert generation > 0
        assert permission.signing_fingerprint_sha256 is None
        assert uid_answer.signing_fingerprint_sha256 is None
        assert permission.signing_source is holder
        assert uid_answer.signing_source is holder
        assert permission.signing_load_generation == generation
        assert uid_answer.signing_load_generation == generation
        read = classify(BN, permission.status, permission.body)
        bound = _signed_binance_uid(read, replace(permission), replace(uid_answer))
        assert bound is not None
        assert bound.fingerprint == f"account:{UID}"
        assert bound.outcome is read.outcome
        assert bound.ip_bound is read.ip_bound
        assert n.shell.shell.runtime.permissions.baseline_identity(BN) is None


def test_hmac_uid_cache_uses_real_loaded_resource_and_reload_needs_one_fresh_get(
    world: World, certs: Certs
) -> None:
    with uid_case(world, certs, hmac_material=HMAC_MATERIAL) as n:
        book = n.shell.shell.runtime.permissions
        book.baseline(BN, f"account:{UID}")  # Declared component DATA, no HUMAN claim.
        n.poll()
        first = n.keys.key(BN)
        assert isinstance(first, HmacSigningKey)
        generation = first.load_generation
        assert type(generation) is int
        assert generation > 0
        assert book.approved(BN)
        assert (
            book.cached_account_uid(
                BN, source=first, generation=generation, signing_fingerprint=None
            )
            == f"account:{UID}"
        )
        n.poll()
        assert n.paths.count("/api/v3/account") == 1
        n.keys.drop(BN)
        n.poll()
        current = n.keys.key(BN)
        assert isinstance(current, HmacSigningKey)
        assert current is not first
        assert current.load_generation == generation
        assert n.manager.generation() == generation
        assert n.paths.count("/api/v3/account") == 2
        assert book.approved(BN)
        assert book.baseline_identity(BN) == f"account:{UID}"
        n.poll()
        assert n.paths.count("/api/v3/account") == 2


@pytest.mark.parametrize("transition", ["reload_same_generation", "replace_native_material"])
def test_hmac_read_pair_change_is_hold_then_new_coherent_pair_is_fresh_without_reapproval(
    world: World, certs: Certs, transition: str
) -> None:
    with uid_case(world, certs, hmac_material=HMAC_MATERIAL) as n:
        book = n.shell.shell.runtime.permissions
        book.baseline(BN, f"account:{UID}")  # The observed UID does not create this baseline.
        n.poll()
        before: list[ReadAnswer] = []
        after: list[ReadAnswer] = []
        permission_row = PERMISSION_READS[BN]
        assert permission_row is not None
        permission_path = permission_row.path

        class ChangeAfterActualPermission:
            def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None:
                answer = n.copied.read(venue, row)
                if row.path == permission_path and answer is not None and not before:
                    # The original pool read has returned: retain its actual DATA, then
                    # perform a real native transition before the UID request is born.
                    before.append(answer)
                    if transition == "replace_native_material":
                        material = b"DECLARED_REPLACEMENT_HMAC_UID_VECTOR"
                        world.store("key_binance_secret", material)
                        n.hmac_material = material
                    n.keys.drop(BN)
                elif row.path == BINANCE_UID_READ.path and answer is not None:
                    after.append(answer)
                return answer

        result = n.shell.shell.check_key_candidate(
            BN,
            ChangeAfterActualPermission(),
            clock=n.clock,
            deadline_ns=n.clock.monotonic_ns() + WAIT_NS,
        )
        assert result.permission is not None
        assert result.permission.fingerprint is None
        assert result.permission.outcome is Outcome.OFF
        assert "ACCOUNT_IDENTITY_UNPROVEN" in result.problems
        assert len(before) == 1
        assert len(after) == 1
        permission, uid_answer = before[0], after[0]
        assert permission.signing_source is not uid_answer.signing_source
        assert permission.signing_fingerprint_sha256 is None
        assert uid_answer.signing_fingerprint_sha256 is None
        first_generation = permission.signing_load_generation
        next_generation = uid_answer.signing_load_generation
        assert type(first_generation) is int
        assert type(next_generation) is int
        assert first_generation > 0
        assert next_generation > 0
        if transition == "reload_same_generation":
            assert next_generation == first_generation
        else:
            assert next_generation > first_generation
        coherent = n.shell.shell.check_key_candidate(
            BN, n.copied, clock=n.clock, deadline_ns=n.clock.monotonic_ns() + WAIT_NS
        )
        assert coherent.permission is not None
        assert coherent.permission.fingerprint == f"account:{UID}"
        assert "ACCOUNT_IDENTITY_UNPROVEN" not in coherent.problems
        n.poll()
        assert book.approved(BN)
        assert book.baseline_identity(BN) == f"account:{UID}"
