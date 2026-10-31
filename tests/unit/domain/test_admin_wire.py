"""The FN0 verb permission table is exact, closed and immutable."""

from typing import cast

import pytest

from trader_domain.admin_wire import (
    ALLOWED_PEERS,
    FORBIDDEN_SETTINGS_NAMESPACES,
    SETTINGS_SET_NAMESPACES,
    VERB_SPECS,
    AdminVerb,
    Confirmation,
    VerbSpec,
    require_settings_namespace,
)

EXPECTED = {
    AdminVerb.MARKET_WATCH: ("lease (at most 2 symbols, 60 s)", {1002}, Confirmation.NONE),
    AdminVerb.MARKET_UNWATCH: ("lease (at most 2 symbols, 60 s)", {1002}, Confirmation.NONE),
    AdminVerb.MARKET_CANDLES: ("read, DATA lane, capped", {1002}, Confirmation.NONE),
    AdminVerb.ACCOUNT_INCOME: ("read", {0, 1002}, Confirmation.NONE),
    AdminVerb.ACCOUNT_EQUITY_SERIES: ("read", {0, 1002}, Confirmation.NONE),
    AdminVerb.SETTINGS_VIEW: ("read", {0, 1002}, Confirmation.NONE),
    AdminVerb.ARCHIVE_STATUS: ("read", {0, 1002, 1003}, Confirmation.NONE),
    AdminVerb.TAPE_STATUS: ("read", {0, 1002, 1003}, Confirmation.NONE),
    AdminVerb.LIVE_LADDER_FREEZE: (
        "risk-reducing",
        {0, 1002, 1003},
        Confirmation.ONE_CLICK,
    ),
    AdminVerb.LIVE_LADDER_STEP_DOWN: ("risk-reducing", {0, 1002}, Confirmation.ONE),
    AdminVerb.LIVE_LADDER_UNFREEZE: ("authority", {0, 1002}, Confirmation.TYPED),
    AdminVerb.ORDERS_MANUAL_PREVIEW: (
        "read (dry_run, no reservation)",
        {1002},
        Confirmation.NONE,
    ),
    AdminVerb.ORDERS_MANUAL_SUBMIT: (
        "manual trade (full chain)",
        {1002},
        Confirmation.CONFIRMATION_SHEET,
    ),
    AdminVerb.ORDERS_MANUAL_AMEND: (
        "manual trade (full chain)",
        {1002},
        Confirmation.CONFIRMATION_SHEET,
    ),
    AdminVerb.ORDERS_MANUAL_CANCEL: ("risk-reducing", {1002}, Confirmation.ONE),
    AdminVerb.ORDERS_MANUAL_CLOSE: ("risk-reducing", {0, 1002}, Confirmation.ONE),
    AdminVerb.ORDERS_MANUAL_PROTECT: ("risk-reducing", {1002}, Confirmation.ONE),
    AdminVerb.FASTPATH_OFF: ("risk-reducing", {0, 1002, 1003}, Confirmation.ONE_CLICK),
    AdminVerb.FASTPATH_ON: ("authority", {0, 1002}, Confirmation.TYPED),
    AdminVerb.NOTIFY_LIST: ("read", {1002}, Confirmation.NONE),
    AdminVerb.NOTIFY_ACK: ("ack", {1002}, Confirmation.NONE),
    AdminVerb.NOTIFY_TEST: ("admin", {1002}, Confirmation.ONE),
    AdminVerb.SETTINGS_SET: ("admin", {0, 1002}, Confirmation.TIGHTEN_ONE_LOOSEN_TYPED),
    AdminVerb.SECURITY_STATUS: ("read", {0, 1002}, Confirmation.NONE),
    AdminVerb.AUDIT_TAIL: ("read", {0, 1002}, Confirmation.NONE),
    AdminVerb.AUDIT_VERIFY: ("read", {0, 1002}, Confirmation.NONE),
    AdminVerb.RELEASE_STATUS: ("read", {0, 1002, 1003}, Confirmation.NONE),
    AdminVerb.GUARD_STATUS: ("read", {0, 1002, 1003}, Confirmation.NONE),
    AdminVerb.OUTAGE_LIST: ("read", {0, 1002, 1003}, Confirmation.NONE),
    AdminVerb.DRILLS_STATUS: ("read", {0, 1002, 1003}, Confirmation.NONE),
    AdminVerb.SYSTEM_RELEASE_ACTIVATE: ("authority", {1002}, Confirmation.TYPED_VERSION),
    AdminVerb.SYSTEM_RELEASE_ROLLBACK: ("authority", {1002}, Confirmation.TYPED_VERSION),
    AdminVerb.BACKUP_EXPORT: ("read (sealed)", {1002}, Confirmation.ONE),
    AdminVerb.WIZARD_STATUS: ("read", {0, 1002}, Confirmation.NONE),
}


def test_all_34_verbs_match_the_plan_permission_table() -> None:
    assert len(AdminVerb) == 34
    assert set(VERB_SPECS) == set(AdminVerb) == set(EXPECTED)
    for verb, (kind, peers, confirmation) in EXPECTED.items():
        spec = VERB_SPECS[verb]
        assert spec.kind == kind
        assert spec.peers == peers
        assert spec.confirmation is confirmation


def test_no_trader_ai_or_unlisted_peer_is_admitted() -> None:
    assert frozenset({0, 1002, 1003}) == ALLOWED_PEERS
    for spec in VERB_SPECS.values():
        assert spec.peers <= ALLOWED_PEERS
        assert 1000 not in spec.peers
        assert all(type(peer) is int for peer in spec.peers)


def test_settings_namespaces_are_exactly_the_plan_allowlist() -> None:
    assert (
        frozenset({"notify.", "ui.", "bench.", "runtime.dash.sse.", "runtime.dash.stale_ms."})
        == SETTINGS_SET_NAMESPACES
    )
    assert not SETTINGS_SET_NAMESPACES & FORBIDDEN_SETTINGS_NAMESPACES
    for namespace in SETTINGS_SET_NAMESPACES:
        assert require_settings_namespace(namespace) == namespace
    for namespace in FORBIDDEN_SETTINGS_NAMESPACES | {"", "other.", "notify.*"}:
        with pytest.raises(ValueError, match="outside the FN0 pin"):
            require_settings_namespace(namespace)
    with pytest.raises(ValueError, match="outside the FN0 pin"):
        require_settings_namespace(1)  # type: ignore[arg-type]


def test_forbidden_verb_families_are_absent_by_construction() -> None:
    forbidden_fragments = (
        "priceMatch",
        "/sapi",
        "credential",
        "leverage",
        "margin",
        "transfer",
        "position.mode",
        "asset.mode",
        "ai.",
    )
    for verb in AdminVerb:
        assert not any(fragment in verb.value for fragment in forbidden_fragments)


def test_verb_spec_rejects_free_form_kinds_peers_and_confirmations() -> None:
    with pytest.raises(ValueError, match="exact plan verb kind"):
        VerbSpec("write", frozenset({1002}), Confirmation.NONE)
    with pytest.raises(TypeError, match="non-empty frozenset"):
        VerbSpec("read", [1002], Confirmation.NONE)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="non-empty frozenset"):
        VerbSpec("read", frozenset(), Confirmation.NONE)
    with pytest.raises(ValueError, match="peer UIDs"):
        VerbSpec("read", frozenset({1000}), Confirmation.NONE)
    with pytest.raises(ValueError, match="peer UIDs"):
        VerbSpec("read", frozenset({True}), Confirmation.NONE)
    with pytest.raises(TypeError, match="native confirmation"):
        VerbSpec("read", frozenset({1002}), "none")  # type: ignore[arg-type]


def test_verb_table_is_immutable() -> None:
    mutable = cast("dict[AdminVerb, VerbSpec]", VERB_SPECS)
    with pytest.raises(TypeError):
        mutable[AdminVerb.WIZARD_STATUS] = VERB_SPECS[AdminVerb.WIZARD_STATUS]
