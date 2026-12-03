"""The FN0 verb permission table is exact, closed and immutable."""

from typing import cast

import pytest

from trader_domain.admin_wire import (
    FORBIDDEN_SETTINGS_NAMESPACES,
    PORTAL_PEERS,
    PORTAL_VERB_SPECS,
    SETTINGS_SET_NAMESPACES,
    AdminVerb,
    PortalConfirmation,
    PortalVerb,
    PortalVerbSpec,
    peer_may,
    require_settings_namespace,
    rule_of,
)

EXPECTED = {
    PortalVerb.MARKET_WATCH: ("lease (at most 2 symbols, 60 s)", {1002}, PortalConfirmation.NONE),
    PortalVerb.MARKET_UNWATCH: ("lease (at most 2 symbols, 60 s)", {1002}, PortalConfirmation.NONE),
    PortalVerb.MARKET_CANDLES: ("read, DATA lane, capped", {1002}, PortalConfirmation.NONE),
    PortalVerb.ACCOUNT_INCOME: ("read", {0, 1002}, PortalConfirmation.NONE),
    PortalVerb.ACCOUNT_EQUITY_SERIES: ("read", {0, 1002}, PortalConfirmation.NONE),
    PortalVerb.SETTINGS_VIEW: ("read", {0, 1002}, PortalConfirmation.NONE),
    PortalVerb.ARCHIVE_STATUS: ("read", {0, 1002, 1003}, PortalConfirmation.NONE),
    PortalVerb.TAPE_STATUS: ("read", {0, 1002, 1003}, PortalConfirmation.NONE),
    PortalVerb.LIVE_LADDER_FREEZE: (
        "risk-reducing",
        {0, 1002, 1003},
        PortalConfirmation.ONE_CLICK,
    ),
    PortalVerb.LIVE_LADDER_STEP_DOWN: ("risk-reducing", {0, 1002}, PortalConfirmation.ONE),
    PortalVerb.LIVE_LADDER_UNFREEZE: ("authority", {0, 1002}, PortalConfirmation.TYPED),
    PortalVerb.ORDERS_MANUAL_PREVIEW: (
        "read (dry_run, no reservation)",
        {1002},
        PortalConfirmation.NONE,
    ),
    PortalVerb.ORDERS_MANUAL_SUBMIT: (
        "manual trade (full chain)",
        {1002},
        PortalConfirmation.CONFIRMATION_SHEET,
    ),
    PortalVerb.ORDERS_MANUAL_AMEND: (
        "manual trade (full chain)",
        {1002},
        PortalConfirmation.CONFIRMATION_SHEET,
    ),
    PortalVerb.ORDERS_MANUAL_CANCEL: ("risk-reducing", {1002}, PortalConfirmation.ONE),
    PortalVerb.ORDERS_MANUAL_CLOSE: ("risk-reducing", {0, 1002}, PortalConfirmation.ONE),
    PortalVerb.ORDERS_MANUAL_PROTECT: ("risk-reducing", {1002}, PortalConfirmation.ONE),
    PortalVerb.FASTPATH_OFF: ("risk-reducing", {0, 1002, 1003}, PortalConfirmation.ONE_CLICK),
    PortalVerb.FASTPATH_ON: ("authority", {0, 1002}, PortalConfirmation.TYPED),
    PortalVerb.NOTIFY_LIST: ("read", {1002}, PortalConfirmation.NONE),
    PortalVerb.NOTIFY_ACK: ("ack", {1002}, PortalConfirmation.NONE),
    PortalVerb.NOTIFY_TEST: ("admin", {1002}, PortalConfirmation.ONE),
    PortalVerb.SETTINGS_SET: ("admin", {0, 1002}, PortalConfirmation.TIGHTEN_ONE_LOOSEN_TYPED),
    PortalVerb.SECURITY_STATUS: ("read", {0, 1002}, PortalConfirmation.NONE),
    PortalVerb.AUDIT_TAIL: ("read", {0, 1002}, PortalConfirmation.NONE),
    PortalVerb.AUDIT_VERIFY: ("read", {0, 1002}, PortalConfirmation.NONE),
    PortalVerb.RELEASE_STATUS: ("read", {0, 1002, 1003}, PortalConfirmation.NONE),
    PortalVerb.GUARD_STATUS: ("read", {0, 1002, 1003}, PortalConfirmation.NONE),
    PortalVerb.OUTAGE_LIST: ("read", {0, 1002, 1003}, PortalConfirmation.NONE),
    PortalVerb.DRILLS_STATUS: ("read", {0, 1002, 1003}, PortalConfirmation.NONE),
    PortalVerb.SYSTEM_RELEASE_ACTIVATE: ("authority", {1002}, PortalConfirmation.TYPED_VERSION),
    PortalVerb.SYSTEM_RELEASE_ROLLBACK: ("authority", {1002}, PortalConfirmation.TYPED_VERSION),
    PortalVerb.BACKUP_EXPORT: ("read (sealed)", {1002}, PortalConfirmation.ONE),
    PortalVerb.WIZARD_STATUS: ("read", {0, 1002}, PortalConfirmation.NONE),
}


def test_all_34_verbs_match_the_plan_permission_table() -> None:
    assert len(PortalVerb) == 34
    assert set(PORTAL_VERB_SPECS) == set(PortalVerb) == set(EXPECTED)
    for verb, (kind, peers, confirmation) in EXPECTED.items():
        spec = PORTAL_VERB_SPECS[verb]
        assert spec.kind == kind
        assert spec.peers == peers
        assert spec.confirmation is confirmation


def test_no_trader_ai_or_unlisted_peer_is_admitted() -> None:
    assert frozenset({0, 1002, 1003}) == PORTAL_PEERS
    for spec in PORTAL_VERB_SPECS.values():
        assert spec.peers <= PORTAL_PEERS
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
    for verb in PortalVerb:
        assert not any(fragment in verb.value for fragment in forbidden_fragments)


def test_verb_spec_rejects_free_form_kinds_peers_and_confirmations() -> None:
    with pytest.raises(ValueError, match="exact plan verb kind"):
        PortalVerbSpec("write", frozenset({1002}), PortalConfirmation.NONE)
    with pytest.raises(TypeError, match="non-empty frozenset"):
        PortalVerbSpec("read", [1002], PortalConfirmation.NONE)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="non-empty frozenset"):
        PortalVerbSpec("read", frozenset(), PortalConfirmation.NONE)
    with pytest.raises(ValueError, match="peer UIDs"):
        PortalVerbSpec("read", frozenset({1000}), PortalConfirmation.NONE)
    with pytest.raises(ValueError, match="peer UIDs"):
        PortalVerbSpec("read", frozenset({True}), PortalConfirmation.NONE)
    with pytest.raises(TypeError, match="native confirmation"):
        PortalVerbSpec("read", frozenset({1002}), "none")  # type: ignore[arg-type]


def test_verb_table_is_immutable() -> None:
    mutable = cast("dict[PortalVerb, PortalVerbSpec]", PORTAL_VERB_SPECS)
    with pytest.raises(TypeError):
        mutable[PortalVerb.WIZARD_STATUS] = PORTAL_VERB_SPECS[PortalVerb.WIZARD_STATUS]


def test_only_implemented_audit_verification_joins_the_served_verbs() -> None:
    assert {verb.value for verb in PortalVerb} & {verb.value for verb in AdminVerb} == {
        "audit.verify"
    }
    for verb in PortalVerb:
        if verb is PortalVerb.AUDIT_VERIFY:
            rule = rule_of(verb.value)
            assert rule is not None
            assert rule.peers == PORTAL_VERB_SPECS[verb].peers
            continue
        assert rule_of(verb.value) is None
        for uid in (0, 1000, 1002, 1003):
            assert not peer_may(verb, uid)  # type: ignore[arg-type]
