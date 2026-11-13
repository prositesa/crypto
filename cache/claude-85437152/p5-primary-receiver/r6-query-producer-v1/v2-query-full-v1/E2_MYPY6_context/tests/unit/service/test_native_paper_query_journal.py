"""Closed QUERY DATA/refusal controls; MODEL markers issue no physical facts.

The genuine read/Writer/JOURNAL/index case is in test_native_paper_receiver_reads.
COMMIT-time and ROLLBACK-error marker tuples here are explicitly MODEL DATA,
as accepted R6 requires; they do not seed the product disposition registry.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from trader.risk import native_paper
from trader.risk.memory_store import InvalidCommit
from trader.sys.service import paper_financial_source as source_module
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_ids import DispatchKey, DispatchPurpose

_QUERY_FIELDS = (
    "format",
    "head_publication_id",
    "served_event_id",
    "served_audit_sequence",
    "served_sequence",
    "served_revision",
    "served_transition_sha256",
    "dispatch_json",
    "evidence_json",
    "effects_json",
    "fills_json",
    "projection",
    "observed_boot_id",
)


def _query_data() -> dict[str, Any]:
    """Syntactic DATA only: no dispatch, Saved, engine or Source is issued."""
    return {
        "format": "trader.native-paper-primary-query.v1",
        "head_publication_id": "a" * 64,
        "served_event_id": "b" * 64,
        "served_audit_sequence": 1,
        "served_sequence": 1,
        "served_revision": 1,
        "served_transition_sha256": "c" * 64,
        "dispatch_json": "{}",
        "evidence_json": "{}",
        "effects_json": "[]",
        "fills_json": "[]",
        "projection": "trader_domain.paper_ports.project_order.v1",
        "observed_boot_id": "11111111-2222-3333-4444-555555555555",
    }


def test_query_origin_data_has_exact_accepted_thirteen_fields() -> None:
    data = _query_data()
    assert set(data) == set(_QUERY_FIELDS)
    assert native_paper._primary_query_data(canonical_bytes(data).decode("ascii")) == data


@pytest.mark.parametrize("missing", _QUERY_FIELDS)
def test_query_origin_data_refuses_every_missing_field(missing: str) -> None:
    data = _query_data()
    del data[missing]
    with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_QUERY_ORIGIN_FIELDS_CHANGED"):
        native_paper._primary_query_data(canonical_bytes(data).decode("ascii"))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("unowned", True),
        ("served_sequence", True),
        ("served_revision", 0),
        ("served_audit_sequence", -1),
        ("served_event_id", "b" * 63),
        ("head_publication_id", "A" * 64),
        ("served_transition_sha256", "g" * 64),
        ("projection", "trader_domain.paper_ports.project_order.v2"),
        ("format", "trader.native-paper-primary-observed.v1"),
    ],
)
def test_query_origin_data_refuses_changed_shape_or_identity(field: str, value: object) -> None:
    data = _query_data()
    data[field] = value
    with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_QUERY_ORIGIN_FIELDS_CHANGED"):
        native_paper._primary_query_data(canonical_bytes(data).decode("ascii"))


def test_query_origin_data_refuses_noncanonical_outer_and_inner_json() -> None:
    data = _query_data()
    with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_QUERY_ORIGIN_FIELDS_CHANGED"):
        native_paper._primary_query_data(json.dumps(data))
    data["dispatch_json"] = "{ }"
    with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_QUERY_ORIGIN_NONCANONICAL"):
        native_paper._primary_query_data(canonical_bytes(data).decode("ascii"))


def test_query_origin_data_refuses_duplicate_original_fill_identity() -> None:
    data = _query_data()
    fill = {
        "trade_id": "DATA",
        "order_id": "DATA",
        "quantity": "1",
        "price": "1",
        "event_time_ms": 0,
        "utc_ns": 0,
    }
    data["fills_json"] = canonical_bytes([fill, fill]).decode("ascii")
    with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_QUERY_ORIGINAL_FILLS_REQUIRED"):
        native_paper._primary_query_data(canonical_bytes(data).decode("ascii"))


def test_query_input_refuses_unissued_shell_before_fields() -> None:
    kind = native_paper.native_paper_query_input_type()
    shell = object.__new__(kind)
    with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_UNISSUED_OR_RETIRED_CAPTURE"):
        native_paper._check_native_paper_query(shell, caller=True)


def test_query_input_refuses_donated_class_and_restores_original(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = native_paper.native_paper_query_input_type()
    getters: list[str] = []

    class Donor:
        def __getattr__(self, name: str) -> object:
            getters.append(name)
            raise AssertionError("donated capture getter ran")

    with monkeypatch.context() as changed:
        changed.setattr(native_paper, "_NativePaperQueryInput", Donor)
        with pytest.raises(InvalidCommit, match="PAPER_PRIMARY_ORIGINAL_CAPTURE_TYPE_REQUIRED"):
            native_paper._check_native_paper_query(Donor(), caller=True)
    assert getters == []
    assert native_paper.native_paper_query_input_type() is original


@pytest.mark.parametrize(
    ("markers", "reaped", "expected"),
    [
        ((), True, "NOT_SENT"),
        ((), False, "UNKNOWN"),
        (("ENTERED", "ROLLED_BACK"), True, "NOT_SENT"),
        (("ENTERED", "ROLLED_BACK"), False, "UNKNOWN"),
        (("ENTERED",), True, "UNKNOWN"),
        (("ENTERED", "BODY_DONE"), True, "UNKNOWN"),
        (("ENTERED", "BODY_DONE", "COMMITTED"), False, "COMMITTED_THEN_REFUSED"),
        (("ENTERED", "BODY_DONE", "COMMITTED", "RECEIPT"), True, "COMMITTED_THEN_REFUSED"),
    ],
)
def test_model_query_disposition_does_not_guess_commit_or_rollback(
    markers: tuple[str, ...],
    reaped: bool,
    expected: str,
) -> None:
    assert source_module._primary_query_failure_kind(markers, reaped=reaped) == expected


def test_model_unknown_working_reservation_prevents_ready_even_with_no_effect_debt() -> None:
    """Terminal DATA mutant only; no ROOT, Source or completion witness is issued."""
    key = DispatchKey("ti_" + "0" * 26, DispatchPurpose.PRIMARY, 0, 0)
    assert (
        source_module._primary_query_terminal_state(
            fresh=True,
            verified=True,
            remaining=(),
            unknown_working=(key,),
        )
        == "HELD"
    )
