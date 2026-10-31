"""E2 pure journal oracles; no file writer, exchange, clock or durability claim."""

import ast
import hashlib
import json
import sys
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from pathlib import Path
from typing import cast

import pytest

from tests.unit.execution.test_order_table import (
    order as native_order_fixture,
)
from tests.unit.execution.test_order_table import (
    snapshot as native_order_snapshot,
)
from tests.unit.execution.test_order_table import (
    stream_event as native_order_event,
)
from trader_domain import exec_journal as journal
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import OrderKind, OrderStatus, Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose, Ownership
from trader_domain.exec_machine import (
    AlgoEngineEvidence,
    AlgoEvidence,
    AlgoPositionEvidence,
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    ReadObservation,
)
from trader_domain.guard_wire import GateOrigin, WriteRequest, decode
from trader_domain.outcomes import ClassifiedOutcome, OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueFill, VenuePosition, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, VenueId


def wire_json(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def make_key(seed: int = 0) -> DispatchKey:
    return DispatchKey(
        "ti_" + "0123456789ABCDEFGHJKMNPQRSTVWXYZ"[seed] * 26, DispatchPurpose.PRIMARY, 0, 0
    )


def key_body(key: DispatchKey) -> dict[str, object]:
    return {
        "intent_id": key.intent_id,
        "purpose": key.purpose.value,
        "attempt": key.attempt,
        "slice": key.slice,
    }


def make_record(seed: int = 0, /, **changes: object) -> journal.DispatchRecord:
    request = wire_json(
        {
            "request_id": f"request-{seed}",
            "venue": "BINANCE",
            "segment": "USD_M",
            "endpoint_id": "SYNTHETIC_ORDER_CREATE",
            "params": {"symbol": "BTCUSDT", "side": "BUY", "quantity": "1"},
            "client_id": "entL00" + "0123456789ABCDEFGHJKMNPQRSTVWXYZ"[seed] * 26,
            "intent_id": make_key(seed).intent_id,
            "envelope": None,
        }
    )
    values: dict[str, object] = {
        "key": make_key(seed),
        "scope": VenueScope(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        ),
        "instrument": InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "kind": OrderKind.ORDER,
        "client_id": "entL00" + "0123456789ABCDEFGHJKMNPQRSTVWXYZ"[seed] * 26,
        "canonical_request": request,
        "request_hash": hashlib.sha256(request).hexdigest(),
        "side": Side.BUY,
        "quantity": Decimal(1),
        "reduce_only": False,
        "origin": GateOrigin.AI,
        "trade_id": None,
        "safety_exit": False,
        "journal_source": "DB",
        "recv_window_ms": 3000,
        "horizon_local_ns": 9_000_000_000,
        "gate_request_sha256": "a" * 64,
        "tx2_boot_id": "boot-a",
        "sign_ts_ms": None,
    }
    values.update(changes)
    if (
        "client_id" in changes
        and changes["client_id"] is not None
        and "canonical_request" not in changes
    ):
        request_body = json.loads(request)
        request_body["client_id"] = changes["client_id"]
        values["canonical_request"] = wire_json(request_body)
        values["request_hash"] = hashlib.sha256(
            cast("bytes", values["canonical_request"])
        ).hexdigest()
    if "canonical_request" in changes and "request_hash" not in changes:
        values["request_hash"] = hashlib.sha256(
            cast("bytes", values["canonical_request"])
        ).hexdigest()
    # The strict domain constructor, not Python annotations, validates these inputs.
    return journal.DispatchRecord(
        cast("DispatchKey", values["key"]),
        cast("VenueScope", values["scope"]),
        cast("InstrumentKey", values["instrument"]),
        cast("ContractFamily", values["family"]),
        cast("OrderKind | None", values["kind"]),
        cast("str | None", values["client_id"]),
        cast("bytes", values["canonical_request"]),
        cast("str", values["request_hash"]),
        cast("Side | None", values["side"]),
        cast("Decimal | None", values["quantity"]),
        cast("bool", values["reduce_only"]),
        cast("GateOrigin", values["origin"]),
        cast("str | None", values["trade_id"]),
        cast("bool", values["safety_exit"]),
        cast("journal.JournalSource", values["journal_source"]),
        cast("int", values["recv_window_ms"]),
        cast("int", values["horizon_local_ns"]),
        cast("str", values["gate_request_sha256"]),
        cast("str", values["tx2_boot_id"]),
        cast("int | None", values["sign_ts_ms"]),
    )


def independent_row(
    seq: int,
    previous: str,
    payload: object,
    *,
    kind: str = "STEP",
    timestamp: int = 123,
    actor: str = "SYSTEM",
    ref: str = "ref-1",
) -> bytes:
    body = {
        "ej_seq": seq,
        "ts_utc_ns": timestamp,
        "kind": kind,
        "actor": actor,
        "ref": ref,
        "payload": payload,
    }
    digest = hashlib.sha256(bytes.fromhex(previous) + wire_json(body)).hexdigest()
    return wire_json({**body, "prev_hash": previous, "row_hash": digest})


def rows_for(record: journal.DispatchRecord) -> tuple[bytes, bytes, bytes]:
    payload = {"key": key_body(record.key), "record": record.body()}
    one = independent_row(1, "0" * 64, payload, kind="INTENT")
    two = independent_row(2, json.loads(one)["row_hash"], payload, kind="DISPATCH", timestamp=124)
    three = independent_row(
        3,
        json.loads(two)["row_hash"],
        {"key": key_body(record.key), "outcome": "recorded-not-authority"},
        kind="OUTCOME",
        timestamp=125,
    )
    return one, two, three


def test_dispatch_record_captures_existing_native_types_without_reading_time_or_signing() -> None:
    record = make_record()
    native_key, native_scope, native_instrument = record.key, record.scope, record.instrument
    body = record.body()
    assert journal.DispatchRecord.from_body(body) == record
    assert record.key is native_key
    assert record.scope is native_scope
    assert record.instrument is native_instrument
    assert record.sign_ts_ms is None
    assert body["request_hash"] == hashlib.sha256(record.canonical_request).hexdigest()
    assert body["gate_request_sha256"] == "a" * 64
    assert body["tx2_boot_id"] == "boot-a"
    with pytest.raises(FrozenInstanceError):
        record.__setattr__("safety_exit", True)


@pytest.mark.parametrize(
    "field",
    [
        "timestamp",
        "recvWindow",
        "signature",
        "api_key",
        "APIKey",
        "authorization",
        "listenKey",
        "X-MBX-APIKEY",
        "password",
    ],
)
def test_canonical_requests_never_hash_or_store_signing_or_credential_fields(field: str) -> None:
    data = wire_json({"nested": [{field: "synthetic-sensitive-canary"}]})
    with pytest.raises(journal.JournalModelError, match="SENSITIVE_FIELD"):
        make_record(canonical_request=data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("request_hash", "0" * 64),
        ("request_hash", "A" * 64),
        ("reduce_only", 1),
        ("safety_exit", "true"),
        ("recv_window_ms", True),
        ("recv_window_ms", 0),
        ("horizon_local_ns", -1),
        ("sign_ts_ms", True),
        ("quantity", 1.0),
        ("quantity", Decimal("NaN")),
        ("quantity", Decimal(-1)),
        ("kind", "ORDER"),
        ("origin", "AI"),
        ("family", "CRYPTO_PERPETUAL"),
        ("journal_source", "WRONG"),
        ("tx2_boot_id", ""),
        ("client_id", "entP00" + "0" * 26),
    ],
)
def test_dispatch_metadata_is_strict_and_never_coerces_or_hides_unknowns(
    field: str, value: object
) -> None:
    with pytest.raises(journal.JournalModelError):
        make_record(**{field: value})


def test_record_keeps_native_unknown_family_and_explicit_gate_signing_time() -> None:
    record = make_record(family=ContractFamily.UNKNOWN, sign_ts_ms=123)
    assert journal.DispatchRecord.from_body(record.body()).family is ContractFamily.UNKNOWN
    assert record.sign_ts_ms == 123
    assert record.body()["side"] == "BUY"
    no_placement = make_record(client_id=None, kind=None, side=None, quantity=None)
    assert journal.DispatchRecord.from_body(no_placement.body()) == no_placement


@pytest.mark.parametrize("payload", [b"{}\n", b'{"x":1,"x":1}', b'{"x":1.0}', b"[]", b"null"])
def test_request_payload_must_be_one_strict_canonical_object(payload: bytes) -> None:
    with pytest.raises(journal.JournalModelError):
        make_record(canonical_request=payload)


def test_hash_and_codec_match_an_independent_complete_row_oracle() -> None:
    payload = {"key": key_body(make_key()), "step": "VERIFIED"}
    expected = independent_row(1, "0" * 64, payload)
    sealed = journal.EjRow.seal(
        ej_seq=1,
        ts_utc_ns=123,
        kind=journal.EjKind.STEP,
        actor="SYSTEM",
        ref="ref-1",
        payload=wire_json(payload),
        prev_hash="0" * 64,
    )
    assert sealed.encode() == expected
    assert journal.EjRow.decode(expected) == sealed
    checked = journal.ej_chain_verify(expected + b"\n")
    assert checked.verified
    assert checked.readable_keys == frozenset({make_key()})
    assert not checked.torn_tail


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ej_seq", 2),
        ("ts_utc_ns", 124),
        ("kind", "STATE"),
        ("actor", "HUMAN"),
        ("ref", "another"),
        ("prev_hash", "1" * 64),
        ("row_hash", "2" * 64),
    ],
)
def test_metadata_link_or_hash_tampering_is_not_a_verified_chain(field: str, value: object) -> None:
    one = rows_for(make_record())[0]
    changed = json.loads(one)
    changed[field] = value
    checked = journal.ej_chain_verify(wire_json(changed) + b"\n")
    assert not checked.verified
    assert checked.readable_keys == frozenset({make_key()})
    assert checked.problems


def test_middle_damage_keeps_every_readable_key_and_marks_all_merged_rows_unverified() -> None:
    one = rows_for(make_record())[0]
    later = independent_row(3, "b" * 64, {"key": key_body(make_key(1)), "step": "later"})
    data = one + b"\nnot-json\n" + later + b"\n"
    checked = journal.ej_chain_verify(data)
    assert not checked.verified
    assert checked.readable_keys == frozenset({make_key(), make_key(1)})
    merged = journal.ej_merge("boot-a.ejl", data, (), merge_ts_utc_ns=500)
    assert len(merged) == 2
    assert all(not row.verified for row in merged)
    assert all(row.kind == "EJ_REPLAY" for row in merged)
    replay = journal.ej_replay(data)
    assert replay.halted
    assert replay.keys == checked.readable_keys


def test_sequence_gap_and_duplicate_are_breaks_even_with_individually_valid_hashes() -> None:
    payload = {"key": key_body(make_key()), "step": "one"}
    one = independent_row(1, "0" * 64, payload)
    gap = independent_row(3, json.loads(one)["row_hash"], payload)
    assert not journal.ej_chain_verify(one + b"\n" + gap + b"\n").verified
    assert not journal.ej_chain_verify(one + b"\n" + one + b"\n").verified
    # SC9.2: a correctly numbered, individually sealed row spliced from another chain.
    linked = independent_row(2, json.loads(one)["row_hash"], payload)
    assert journal.ej_chain_verify(one + b"\n" + linked + b"\n").verified
    spliced = independent_row(2, "f" * 64, payload)
    checked = journal.ej_chain_verify(one + b"\n" + spliced + b"\n")
    assert not checked.verified
    assert checked.problems == ("EJ_CHAIN_BREAK",)


def test_only_an_incomplete_final_append_is_a_torn_tail() -> None:
    one, two, _ = rows_for(make_record())
    intact = one + b"\n" + two + b"\n"
    result = journal.ej_chain_verify(intact + b'{"ej_seq":3,"payload":')
    assert result.verified
    assert result.torn_tail
    assert len(result.rows) == 2
    assert result.readable_keys == frozenset({make_key()})
    assert journal.ej_chain_verify(intact + b"\x00" * 300).verified
    assert journal.ej_chain_verify(b"").verified


@pytest.mark.parametrize("bad", [b'{"x":NaN}', b'{"x":}', b'{"x":1,"x":1}', b'{"ej_seq":true}'])
def test_complete_invalid_final_json_or_schema_is_never_waived_as_a_torn_tail(bad: bytes) -> None:
    checked = journal.ej_chain_verify(bad)
    assert not checked.verified
    assert not checked.torn_tail


def test_nonzero_data_after_a_spare_hole_is_broken_but_its_keys_are_still_fenced() -> None:
    one = rows_for(make_record())[0]
    two = independent_row(
        2, json.loads(one)["row_hash"], {"key": key_body(make_key(1)), "step": "after"}
    )
    checked = journal.ej_chain_verify(one + b"\n\x00\x00" + two + b"\n")
    assert not checked.verified
    assert checked.readable_keys == frozenset({make_key(), make_key(1)})


def test_merge_is_restartable_by_file_and_sequence_with_original_time_and_no_rewrite() -> None:
    one, two, three = rows_for(make_record(journal_source="EMERGENCY", safety_exit=True))
    first = journal.ej_merge("boot-a.ejl", one + b"\n", (), merge_ts_utc_ns=500)
    rest = journal.ej_merge("boot-a.ejl", b"\n".join((one, two, three)), first, merge_ts_utc_ns=600)
    again = journal.ej_merge("boot-a.ejl", b"\n".join((one, two, three)), rest, merge_ts_utc_ns=700)
    assert again == rest
    assert len(rest) == 3
    assert rest[0] is first[0]
    assert rest[0].ts_utc_ns == 500
    assert rest[1].ts_utc_ns == 600
    assert rest[1].original_ts_utc_ns == 124
    body = json.loads(rest[0].payload)
    assert body["ej_file"] == "boot-a.ejl"
    assert body["ej_seq"] == 1
    assert body["record"]["journal_source"] == "EMERGENCY"
    assert body["original_ts_utc_ns"] == 123
    with pytest.raises(journal.JournalModelError, match="TIME_REGRESSION"):
        journal.ej_merge("boot-a.ejl", one, rest, merge_ts_utc_ns=499)


def test_an_existing_replay_identity_cannot_be_overwritten_by_a_new_valid_chain() -> None:
    one = rows_for(make_record())[0]
    merged = journal.ej_merge("boot-a.ejl", one, (), merge_ts_utc_ns=500)
    changed = independent_row(1, "0" * 64, {"key": key_body(make_key()), "step": "different"})
    with pytest.raises(journal.JournalConflictError, match="REPLAY_ID_CONFLICT"):
        journal.ej_merge("boot-a.ejl", changed, merged, merge_ts_utc_ns=600)
    with pytest.raises(journal.JournalConflictError, match="DUPLICATE_REPLAY_ID"):
        journal.ej_merge("boot-a.ejl", one, merged + merged, merge_ts_utc_ns=600)


def test_reserved_merge_fields_are_not_silently_overwritten() -> None:
    row = independent_row(1, "0" * 64, {"ej_file": "foreign", "key": key_body(make_key())})
    with pytest.raises(journal.JournalConflictError, match="RESERVED_REPLAY_FIELDS"):
        journal.ej_merge("boot-a.ejl", row, (), merge_ts_utc_ns=1000)


def test_pure_replay_coalesces_a_late_db_commit_and_never_invents_exchange_state() -> None:
    original = make_record()
    emergency = replace(original, journal_source="EMERGENCY", safety_exit=original.safety_exit)
    # The source tag is metadata; safety admission remains a future trusted owner responsibility.
    # Keep every other immutable record field equal, as a late tx1 commit would be.
    data = b"\n".join(rows_for(emergency))
    replay = journal.ej_replay(data, (original,))
    assert not replay.halted
    assert replay.keys == frozenset({original.key})
    assert len(replay.dispatches) == 1
    item = replay.dispatches[0]
    assert item.marked_sent
    assert item.sources == frozenset({"DB", "EMERGENCY"})
    assert item.record == original
    assert len(item.notes) == 1
    assert not hasattr(item, "filled_quantity")
    assert not hasattr(item, "position")
    assert journal.ej_replay(data, (original,)) == replay


def test_reserved_only_and_sent_without_result_keep_distinct_recorded_stages() -> None:
    one, two, _ = rows_for(make_record())
    reserved = journal.ej_replay(one).dispatches[0]
    unresolved = journal.ej_replay(one + b"\n" + two).dispatches[0]
    assert not reserved.marked_sent
    assert unresolved.marked_sent
    assert reserved.notes == unresolved.notes == ()
    # No automatic resend/NOT_SENT/native FILLED decision is inferred here.
    assert reserved.record == unresolved.record


def test_conflicting_late_commit_is_halted_without_losing_the_key_fence() -> None:
    first = make_record()
    wrong = make_record(quantity=Decimal(2))
    replay = journal.ej_replay(rows_for(wrong)[0], (first,))
    assert replay.halted
    assert replay.keys == frozenset({first.key})
    assert replay.dispatches[0].record == first


def test_one_client_id_on_two_dispatch_keys_halts_replay() -> None:
    """The duplicate-order fence also holds in replay, not only in the journal sink."""
    first = make_record()
    other_slice = replace(
        first,
        key=DispatchKey(
            first.key.intent_id, first.key.purpose, first.key.attempt, first.key.slice + 1
        ),
    )
    assert first.client_id is not None
    assert other_slice.client_id == first.client_id
    clean = journal.ej_replay(b"", (first,))
    assert not clean.halted
    assert clean.problems == ()
    replay = journal.ej_replay(b"", (first, other_slice))
    assert replay.halted
    assert replay.problems == ("EJ_CLIENT_ID_CONFLICT",)
    assert replay.keys == frozenset({first.key, other_slice.key})


def test_payload_key_disagreement_preserves_both_readable_keys_and_cannot_be_verified() -> None:
    data = independent_row(
        1, "0" * 64, {"key": key_body(make_key(1)), "record": make_record().body()}, kind="INTENT"
    )
    checked = journal.ej_chain_verify(data)
    assert not checked.verified
    assert checked.readable_keys == frozenset({make_key(), make_key(1)})
    replay = journal.ej_replay(data)
    assert replay.halted
    assert replay.keys == checked.readable_keys


def test_note_captures_existing_evidence_and_never_grants_execution_authority() -> None:
    ev = LocalEvidence(LocalAction.TX1_COMMITTED, 7)
    data = journal.note_payload(make_key(), ev)
    assert json.loads(data) == {
        "key": key_body(make_key()),
        "evidence": {
            "action": "TX1_COMMITTED",
            "observed_mono_ns": 7,
            "sent_exchange_ms": None,
            "acceptance_horizon_mono_ns": None,
        },
    }
    with pytest.raises(journal.JournalModelError):
        journal.note_payload(make_key(), cast("LocalEvidence", object()))


def test_journal_module_keeps_the_explicit_e2_stdlib_domain_boundary() -> None:
    tree = ast.parse(Path(journal.__file__).read_text(encoding="utf-8"))
    roots = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert roots <= sys.stdlib_module_names | {"trader_domain"}
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert calls.isdisjoint({"open", "eval", "exec", "__import__"})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("venue", "KRAKEN"),
        ("segment", "COIN_M"),
        ("intent_id", "ti_" + "1" * 26),
        ("client_id", "entL00" + "1" * 26),
    ],
)
def test_native_wire_identity_cannot_be_retagged_by_dispatch_metadata(
    field: str, value: str
) -> None:
    request = json.loads(make_record().canonical_request)
    request[field] = value
    with pytest.raises(journal.JournalModelError, match="BINDING_MISMATCH"):
        make_record(canonical_request=wire_json(request))


def test_native_wire_schema_is_required_instead_of_a_success_shaped_arbitrary_object() -> None:
    with pytest.raises(journal.JournalModelError, match="INVALID_REQUEST"):
        make_record(canonical_request=wire_json({"status": "success"}))


def test_malformed_dispatch_preserves_readable_native_key_and_client_id_fences() -> None:
    body = make_record().body()
    body["family"] = "not-a-native-family"
    data = independent_row(
        1, "0" * 64, {"key": key_body(make_key()), "record": body}, kind="INTENT"
    )
    checked = journal.ej_chain_verify(data)
    assert not checked.verified
    assert checked.readable_keys == frozenset({make_key()})
    assert checked.readable_client_ids == frozenset({"entL00" + "0" * 26})
    replay = journal.ej_replay(data)
    assert replay.halted
    assert replay.keys == checked.readable_keys
    assert replay.client_ids == checked.readable_client_ids


@pytest.mark.parametrize("kind", ["algo", "engine", "position"])
def test_actual_algo_evidence_union_keeps_missing_native_facts_missing(kind: str) -> None:
    rec = make_record()
    if kind == "position":
        read = ReadObservation[VenuePosition](
            rec.scope,
            rec.instrument,
            rec.family,
            rec.client_id or "",
            9,
            VenueResult[VenuePosition](
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, "SYNTHETIC_UNAVAILABLE"), None
            ),
        )
        evidence: journal.JournalEvidence = AlgoPositionEvidence(read, 9)
    elif kind == "engine":
        evidence = AlgoEngineEvidence(
            EvidenceSource.STREAM, rec.scope, rec.instrument, rec.family, rec.client_id or "", 9
        )
    else:
        evidence = AlgoEvidence(
            EvidenceSource.STREAM, rec.scope, rec.instrument, rec.family, rec.client_id or "", 9
        )
    body = json.loads(journal.note_payload(rec.key, evidence))["evidence"]
    assert body["observed_mono_ns"] == 9
    if kind == "position":
        assert body["observation"]["result"]["snapshot"] is None
        assert body["observation"]["result"]["outcome"]["outcome_class"] == "INDETERMINATE"
    else:
        assert body["event"] is None
        assert body["result"] is None


def _sealed_unicode_tail() -> tuple[journal.EjRow, journal.EjRow, bytes, int]:
    first = journal.EjRow.seal(
        ej_seq=1,
        ts_utc_ns=123,
        kind=journal.EjKind.STEP,
        actor="SYSTEM",
        ref="first",
        payload=wire_json({"key": key_body(make_key()), "step": "before-tail"}),
        prev_hash="0" * 64,
    )
    second = journal.EjRow.seal(
        ej_seq=2,
        ts_utc_ns=124,
        kind=journal.EjKind.STEP,
        actor="\u0627",
        ref="second",
        payload=wire_json({"key": key_body(make_key(1)), "step": "unicode-tail"}),
        prev_hash=first.row_hash,
    )
    encoded = second.encode()
    return first, second, encoded, encoded.index(rb"\u0627")


@pytest.mark.parametrize("hex_digits", [0, 1, 2, 3])
def test_writer_produced_unicode_escape_cut_at_eof_is_torn_without_halting(hex_digits: int) -> None:
    first, _, encoded, escape_at = _sealed_unicode_tail()
    prefix = encoded[: escape_at + 2 + hex_digits]
    data = first.encode() + b"\n" + prefix
    checked = journal.ej_chain_verify(data)
    assert checked.verified
    assert checked.torn_tail
    assert checked.rows == (first,)
    assert checked.problems == ()
    assert not journal.ej_replay(data).halted


@pytest.mark.parametrize("damage", ["complete-bad-hex", "nonfinal-cut"])
def test_malformed_or_nonfinal_unicode_row_is_a_break_instead_of_a_torn_tail(damage: str) -> None:
    first, second, encoded, escape_at = _sealed_unicode_tail()
    if damage == "complete-bad-hex":
        tail = encoded[:escape_at] + rb"\u06x7" + encoded[escape_at + 6 :] + b"\n"
    else:
        later = journal.EjRow.seal(
            ej_seq=3,
            ts_utc_ns=125,
            kind=journal.EjKind.STEP,
            actor="SYSTEM",
            ref="later",
            payload=wire_json({"key": key_body(make_key(2)), "step": "after-corruption"}),
            prev_hash=second.row_hash,
        )
        tail = encoded[: escape_at + 4] + b"\n" + later.encode() + b"\n"
    checked = journal.ej_chain_verify(first.encode() + b"\n" + tail)
    assert not checked.verified
    assert not checked.torn_tail
    assert journal.ej_replay(first.encode() + b"\n" + tail).halted
    if damage == "nonfinal-cut":
        assert make_key(2) in checked.readable_keys


def _native_note_evidence(kind: str) -> tuple[journal.JournalEvidence, frozenset[str]]:
    record = make_record()
    direct_id = "entL00" + "1" * 26
    position_id = "entL00" + "2" * 26
    fills_id = "entL00" + "3" * 26
    position = ReadObservation[VenuePosition](
        record.scope,
        record.instrument,
        record.family,
        position_id,
        9,
        VenueResult[VenuePosition](
            ClassifiedOutcome(OutcomeClass.INDETERMINATE, "SYNTHETIC_UNAVAILABLE"), None
        ),
    )
    if kind == "algo":
        fills = ReadObservation[tuple[VenueFill, ...]](
            record.scope,
            record.instrument,
            record.family,
            fills_id,
            9,
            VenueResult[tuple[VenueFill, ...]](
                ClassifiedOutcome(OutcomeClass.INDETERMINATE, "SYNTHETIC_UNAVAILABLE"), None
            ),
        )
        evidence: journal.JournalEvidence = AlgoEvidence(
            EvidenceSource.STREAM,
            record.scope,
            record.instrument,
            record.family,
            direct_id,
            9,
            position=position,
            cover_fills=fills,
        )
        expected = frozenset({direct_id, position_id, fills_id})
    elif kind == "engine":
        evidence = AlgoEngineEvidence(
            EvidenceSource.STREAM, record.scope, record.instrument, record.family, direct_id, 9
        )
        expected = frozenset({direct_id})
    else:
        evidence = AlgoPositionEvidence(position, 9)
        expected = frozenset({position_id})
    return evidence, expected


@pytest.mark.parametrize("kind", ["algo", "engine", "position"])
def test_native_note_identities_survive_a_damaged_dispatch_without_inference(kind: str) -> None:
    evidence, expected_ids = _native_note_evidence(kind)
    payload = journal.note_payload(make_key(), evidence)
    note = journal.EjRow.seal(
        ej_seq=2,
        ts_utc_ns=124,
        kind=journal.EjKind.OUTCOME,
        actor="SYSTEM",
        ref="note",
        payload=payload,
        prev_hash="f" * 64,
    )
    data = b'{"kind":"INTENT","payload":\n' + note.encode() + b"\n"
    checked = journal.ej_chain_verify(data)
    assert not checked.verified
    assert checked.readable_keys == frozenset({make_key()})
    assert checked.readable_client_ids == expected_ids
    replay = journal.ej_replay(data)
    assert replay.halted
    assert replay.keys == frozenset({make_key()})
    assert replay.client_ids == expected_ids
    assert "entL00" + "0" * 26 not in replay.client_ids
    assert replay.dispatches[0].record is None
    merged = journal.ej_merge("broken-notes.ejl", data, (), merge_ts_utc_ns=200)
    assert len(merged) == 1
    assert not merged[0].verified


def test_note_identity_salvage_ignores_unowned_ids_and_owned_looking_free_text() -> None:
    record = make_record()
    free_text = "entL00" + "7" * 26
    position = ReadObservation[VenuePosition](
        record.scope,
        record.instrument,
        record.family,
        "foreign-manual-order",
        9,
        VenueResult[VenuePosition](ClassifiedOutcome(OutcomeClass.INDETERMINATE, free_text), None),
    )
    evidence = AlgoEvidence(
        EvidenceSource.STREAM,
        record.scope,
        record.instrument,
        record.family,
        "external-native-id",
        9,
        position=position,
    )
    note = journal.EjRow.seal(
        ej_seq=2,
        ts_utc_ns=124,
        kind=journal.EjKind.OUTCOME,
        actor="SYSTEM",
        ref="negative",
        payload=journal.note_payload(record.key, evidence),
        prev_hash="f" * 64,
    )
    data = b"broken-intent\n" + note.encode() + b"\n"
    assert journal.ej_chain_verify(data).readable_client_ids == frozenset()
    replay = journal.ej_replay(data)
    assert replay.halted
    assert replay.keys == frozenset({record.key})
    assert replay.client_ids == frozenset()


def test_sensitive_field_in_a_valid_native_params_map_is_still_refused() -> None:
    request = json.loads(make_record().canonical_request)
    request["params"]["listenKey"] = "synthetic-sensitive-canary"
    encoded = wire_json(request)
    native = decode(WriteRequest, encoded)
    assert native.params["listenKey"] == "synthetic-sensitive-canary"
    with pytest.raises(journal.JournalModelError, match="SENSITIVE_FIELD"):
        make_record(canonical_request=encoded)


def test_every_nonempty_proper_prefix_of_a_generated_canonical_row_is_a_torn_append() -> None:
    first, _, _, _ = _sealed_unicode_tail()
    row = journal.EjRow.seal(
        ej_seq=2,
        ts_utc_ns=124,
        kind=journal.EjKind.STEP,
        actor="\u0627",
        ref="prefixes",
        payload=wire_json(
            {
                "array": [True, False, None, -17, "\U0001f600"],
                "key": key_body(make_key(1)),
                "negative": -12,
            }
        ),
        prev_hash=first.row_hash,
    )
    encoded = row.encode()
    intact = first.encode() + b"\n"
    for end in range(1, len(encoded)):
        checked = journal.ej_chain_verify(intact + encoded[:end])
        assert checked.verified, f"canonical prefix cut {end}"
        assert checked.torn_tail, f"canonical prefix cut {end}"
        assert checked.rows == (first,), f"canonical prefix cut {end}"


@pytest.mark.parametrize(
    "broken",
    [
        rb'{"a":truX',
        rb'{"a":nulX',
        rb'{"a":-0',
        rb'{"a":01',
        rb'{"a":"\u06x',
        rb'{"a":true,}',
        rb'{"a":null}',
        rb'{"a":-17}',
    ],
)
def test_invalid_prefixes_and_complete_bad_payloads_are_not_torn(broken: bytes) -> None:
    checked = journal.ej_chain_verify(broken)
    assert not checked.verified
    assert not checked.torn_tail


@pytest.mark.parametrize("path", ["event", "snapshot", "fill-snapshots"])
def test_native_event_result_and_cover_fill_identities_are_structural_only(path: str) -> None:
    record = make_record()
    own = native_order_fixture()
    client_id = "entL00" + "6" * 26
    accepted = ClassifiedOutcome(OutcomeClass.ACCEPTED, "SYNTHETIC_NATIVE_READ")
    if path == "event":
        event = native_order_event(
            own, OrderStatus.NEW, Decimal(0), observed=9, client_id=client_id
        )
        evidence: journal.JournalEvidence = AlgoEngineEvidence(
            EvidenceSource.STREAM,
            record.scope,
            record.instrument,
            record.family,
            "external-direct-id",
            9,
            event=event,
        )
    elif path == "snapshot":
        snapshot = native_order_snapshot(own, client_id=client_id)
        evidence = AlgoEngineEvidence(
            EvidenceSource.QUERY,
            record.scope,
            record.instrument,
            record.family,
            "external-direct-id",
            9,
            result=VenueResult(accepted, snapshot),
        )
    else:
        fill = VenueFill(
            scope=record.scope,
            key=record.instrument,
            trade_id="synthetic-trade",
            order_id="synthetic-order",
            client_id=client_id,
            side=Side.BUY,
            quantity=Decimal(1),
            price=Decimal(100),
            commission=None,
            commission_asset=None,
            realized_pnl=None,
            event_time_ms=1,
            ownership=Ownership.OWN,
        )
        observation = ReadObservation[tuple[VenueFill, ...]](
            record.scope,
            record.instrument,
            record.family,
            "external-read-id",
            9,
            VenueResult[tuple[VenueFill, ...]](accepted, (fill,)),
        )
        evidence = AlgoEvidence(
            EvidenceSource.STREAM,
            record.scope,
            record.instrument,
            record.family,
            "external-direct-id",
            9,
            cover_fills=observation,
        )
    row = journal.EjRow.seal(
        ej_seq=1,
        ts_utc_ns=124,
        kind=journal.EjKind.OUTCOME,
        actor="SYSTEM",
        ref="native-path",
        payload=journal.note_payload(record.key, evidence),
        prev_hash="0" * 64,
    )
    data = row.encode() + b"\n"
    checked = journal.ej_chain_verify(data)
    assert checked.verified
    assert checked.readable_client_ids == frozenset({client_id})
    replay = journal.ej_replay(data)
    assert not replay.halted
    assert replay.client_ids == frozenset({client_id})
    assert replay.dispatches[0].record is None
