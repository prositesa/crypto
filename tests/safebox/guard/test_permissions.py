"""SI6 permissions: G2's states, the one re-read cadence, RELAY_PATH, the WITHDRAW resume record.

Owner document: .cache/si-design/PLAN.md section 4.5 "Permission states" and task SI6 (tests
"permissions" and "FakeOKX answering 503 on account config for 2 h"; mutations "UNKNOWN latched
as human-only; UNKNOWN spread to all venues; NOT_CONNECTED treated as UNKNOWN; READ_FAILED keeps
the last OFF beyond 1,800 s; a 401 treated as transient; the others-resume record survives a new
ON"). The G2 decision itself is rules._g2_permissions, run here on the states this book gives.
"""

from dataclasses import replace

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.guard.fakes import FakeVenue
from trader_safebox.codes import GuardCode
from trader_safebox.consent.permissions import (
    FAST_RETRY_NS,
    NORMAL_NS,
    Notice,
    Outcome,
    PermissionBook,
    PermissionRead,
    Reason,
    classify,
)
from trader_safebox.guard import rules
from trader_safebox.wire import GateEffect, PermissionState, Venue

S = 1_000_000_000
T0 = gs.NOW_NS
ALL = (Venue.BINANCE, Venue.BYBIT, Venue.OKX, Venue.KRAKEN)
OFF = PermissionRead(outcome=Outcome.OFF, fingerprint="account:12345")
ON = PermissionRead(outcome=Outcome.ON, fingerprint="account:12345")
FAILED = PermissionRead(outcome=Outcome.READ_FAILED)
REFUSED = PermissionRead(outcome=Outcome.AUTH_REFUSED)


def book(*venues: Venue, kraken_connected: bool = True) -> PermissionBook:
    found = venues or ALL
    connected = {v: v is not Venue.KRAKEN or kraken_connected for v in found}
    permissions = PermissionBook.boot(connected, T0)
    for venue in found:
        permissions.baseline(venue, "account:12345")
        permissions.observe(venue, OFF, T0)
    return permissions


def g2(permissions: PermissionBook, venue: Venue, now_ns: int) -> GuardCode | None:
    """rules' G2 on the states this book gives (every other check at its baseline)."""
    items = []
    for v in ALL:
        item = gs.venue(v)
        items.append(
            replace(
                item,
                permission=permissions.state(v, now_ns),
                fingerprint_approved=permissions.approved(v),
            )
        )
    view = replace(
        gs.view(*items, now_ns=now_ns),
        human_resumes=permissions.human_resumes(),
    )
    ctx = rules._Ctx(
        request=gs.entry(v=venue),
        envelope=gs.envelope(),
        view=view,
        venue=view.venues[venue],
        state=gs.state(*ALL),
        ceilings=gs.ceilings(),
        steps=gs.steps_at(ALL),
        canary=gs.canary_off(),
        cited=None,
        marks=gs.marks(view),
        effect=GateEffect.RISK_INCREASING,
    )
    return rules._g2_permissions(ctx)


# --- parsing --------------------------------------------------------------------------------------


@pytest.mark.parametrize("venue", ALL)
def test_each_venue_parses_off_and_on(venue: Venue) -> None:
    fake = FakeVenue(venue=venue)
    assert classify(venue, *fake.permission()).outcome is Outcome.OFF
    fake.permission_on = True
    assert classify(venue, *fake.permission()).outcome is Outcome.ON


def test_transport_failures_are_read_failed_and_auth_is_refused() -> None:
    for status in (None, 500, 503, 429, 418):
        assert classify(Venue.BYBIT, status, "").outcome is Outcome.READ_FAILED
    assert classify(Venue.BYBIT, 401, "{}").outcome is Outcome.AUTH_REFUSED
    assert classify(Venue.BINANCE, 400, '{"code":-2015}').outcome is Outcome.AUTH_REFUSED
    assert classify(Venue.OKX, 200, '{"code":"50013"}').outcome is Outcome.READ_FAILED
    assert classify(Venue.BYBIT, 200, '{"retCode":10006}').outcome is Outcome.READ_FAILED


def test_an_unknown_permission_token_is_schema_drift() -> None:
    fake = FakeVenue(venue=Venue.BINANCE, unknown_token=True)
    assert classify(Venue.BINANCE, *fake.permission()).outcome is Outcome.UNPARSEABLE
    okx = '{"code":"0","data":[{"perm":"read_only,trade,lend","ip":"84.8.101.215"}]}'
    assert classify(Venue.OKX, 200, okx).outcome is Outcome.UNPARSEABLE
    permissions = book()
    permissions.observe(Venue.OKX, PermissionRead(outcome=Outcome.UNPARSEABLE), T0 + S)
    assert permissions.state(Venue.OKX, T0 + S) is PermissionState.UNKNOWN
    assert permissions.reason(Venue.OKX, T0 + S) is Reason.VENUE_SCHEMA_DRIFT


def test_a_key_not_bound_to_the_relay_ip_blocks_that_venue() -> None:
    fake = FakeVenue(venue=Venue.BYBIT, ip_list=("1.2.3.4",))
    read = classify(Venue.BYBIT, *fake.permission())
    assert read.outcome is Outcome.OFF
    assert not read.ip_bound
    permissions = book()
    permissions.observe(Venue.BYBIT, read, T0 + S)
    assert not permissions.approved(Venue.BYBIT)
    assert permissions.reason(Venue.BYBIT, T0 + S) is Reason.IP_ALLOWLIST
    assert g2(permissions, Venue.BYBIT, T0 + S) is GuardCode.PERMISSION
    assert g2(permissions, Venue.BINANCE, T0 + S) is None


def test_a_fingerprint_change_blocks_that_venue_until_approved() -> None:
    permissions = book()
    permissions.baseline(Venue.OKX, "fp-A")
    permissions.observe(Venue.OKX, PermissionRead(outcome=Outcome.OFF, fingerprint="fp-B"), T0 + S)
    assert g2(permissions, Venue.OKX, T0 + S) is GuardCode.PERMISSION
    assert permissions.reason(Venue.OKX, T0 + S) is Reason.FINGERPRINT
    permissions.approve(Venue.OKX, "fp-B")
    assert g2(permissions, Venue.OKX, T0 + S) is None


# --- the plan's permission tests ---------------------------------------------------------------


def test_a_single_bybit_5xx_with_a_good_retry_at_30s_blocks_nothing() -> None:
    permissions = book()
    permissions.observe(Venue.BYBIT, FAILED, T0 + NORMAL_NS)
    assert permissions.next_read_ns(Venue.BYBIT) == T0 + NORMAL_NS + FAST_RETRY_NS
    assert g2(permissions, Venue.BYBIT, T0 + NORMAL_NS + S) is None
    permissions.observe(Venue.BYBIT, OFF, T0 + NORMAL_NS + FAST_RETRY_NS)
    assert all(g2(permissions, v, T0 + NORMAL_NS + FAST_RETRY_NS) is None for v in ALL)


def test_bybit_5xx_for_1800s_blocks_only_bybit_then_an_off_read_clears_it() -> None:
    permissions = book()
    t = T0
    while t < T0 + 1_800 * S:
        t = permissions.next_read_ns(Venue.BYBIT) or t
        permissions.observe(Venue.BYBIT, FAILED, t)
        for venue in (Venue.BINANCE, Venue.OKX, Venue.KRAKEN):
            if permissions.due(venue, t):
                permissions.observe(venue, OFF, t)
    assert permissions.state(Venue.BYBIT, t) is PermissionState.UNKNOWN
    assert g2(permissions, Venue.BYBIT, t) is GuardCode.PERMISSION
    assert [g2(permissions, v, t) for v in (Venue.BINANCE, Venue.OKX, Venue.KRAKEN)] == [None] * 3
    permissions.observe(Venue.BYBIT, OFF, t + S)
    assert g2(permissions, Venue.BYBIT, t + S) is None
    assert permissions.human_resumes() == ()


def test_read_failed_keeps_the_last_off_exactly_until_1800s() -> None:
    permissions = book()
    permissions.observe(Venue.BYBIT, FAILED, T0 + 10 * S)
    assert permissions.state(Venue.BYBIT, T0 + 1_799 * S) is PermissionState.OFF
    assert permissions.state(Venue.BYBIT, T0 + 1_800 * S) is PermissionState.UNKNOWN


def test_a_bybit_401_blocks_bybit_only_with_venue_key_invalid() -> None:
    permissions = book()
    permissions.observe(Venue.BYBIT, REFUSED, T0 + S)
    assert permissions.state(Venue.BYBIT, T0 + S) is PermissionState.UNKNOWN
    assert permissions.reason(Venue.BYBIT, T0 + S) is Reason.VENUE_KEY_INVALID
    assert g2(permissions, Venue.BYBIT, T0 + S) is GuardCode.PERMISSION
    assert g2(permissions, Venue.BINANCE, T0 + S) is None


def test_all_four_rejecting_for_ten_minutes_gives_relay_path_and_resumes_by_itself() -> None:
    permissions = book()
    notices: list[Notice] = []
    for step in range(20):
        at = T0 + (step + 1) * 30 * S
        for venue in ALL:
            notices.extend(permissions.observe(venue, REFUSED, at))
    assert permissions.relay_path
    assert [n.kind for n in notices].count("RELAY_PATH") == 1
    assert permissions.reason(Venue.OKX, T0 + 600 * S) is Reason.RELAY_PATH
    later = T0 + 601 * S
    cleared: list[Notice] = []
    for venue in ALL:
        cleared.extend(permissions.observe(venue, OFF, later))
    assert [n.kind for n in cleared].count("RELAY_PATH_CLEARED") == 1
    assert all(g2(permissions, v, later) is None for v in ALL)
    assert permissions.human_resumes() == ()


def test_kraken_not_connected_is_ignored_by_g2_and_relay_path() -> None:
    permissions = book(kraken_connected=False)
    assert permissions.state(Venue.KRAKEN, T0) is PermissionState.NOT_CONNECTED
    assert permissions.reason(Venue.KRAKEN, T0) is None
    for venue in (Venue.BINANCE, Venue.BYBIT, Venue.OKX):
        assert g2(permissions, venue, T0 + S) is None
    for venue in (Venue.BINANCE, Venue.BYBIT):
        permissions.observe(venue, REFUSED, T0 + S)
    assert not permissions.relay_path  # OKX still reads fine; Kraken does not count


def test_okx_on_blocks_all_then_the_tap_resumes_others_and_okx_waits_for_off_plus_start() -> None:
    permissions = book()
    permissions.observe(Venue.OKX, ON, T0 + S)
    assert all(g2(permissions, v, T0 + S) is GuardCode.PERMISSION for v in ALL)
    assert permissions.others_fine(Venue.OKX, "r1", T0 + 2 * S) is not None
    assert g2(permissions, Venue.BINANCE, T0 + 2 * S) is None
    assert g2(permissions, Venue.OKX, T0 + 2 * S) is GuardCode.PERMISSION
    assert not permissions.start(Venue.OKX)  # no OFF read since the ON
    permissions.observe(Venue.OKX, OFF, T0 + 3 * S)
    assert g2(permissions, Venue.OKX, T0 + 3 * S) is GuardCode.PERMISSION  # human-only
    assert permissions.start(Venue.OKX)
    assert g2(permissions, Venue.OKX, T0 + 4 * S) is None


def test_a_second_on_after_the_tap_blocks_all_again() -> None:
    permissions = book()
    permissions.observe(Venue.OKX, ON, T0 + S)
    permissions.others_fine(Venue.OKX, "r1", T0 + 2 * S)
    assert g2(permissions, Venue.BINANCE, T0 + 2 * S) is None
    permissions.observe(Venue.BYBIT, ON, T0 + 3 * S)
    assert permissions.human_resumes() == ()  # a new ON voids the record
    assert all(g2(permissions, v, T0 + 3 * S) is GuardCode.PERMISSION for v in ALL)


def test_a_risky_permission_event_is_on_at_once() -> None:
    permissions = book()
    permissions.risky_permission_event(Venue.BINANCE)
    assert permissions.state(Venue.BINANCE, T0 + S) is PermissionState.ON
    assert all(g2(permissions, v, T0 + S) is GuardCode.PERMISSION for v in ALL)


def test_reads_failing_for_90s_after_boot_resume_within_30s_of_the_first_good_read() -> None:
    permissions = PermissionBook.boot(dict.fromkeys(ALL, True), T0)
    assert permissions.state(Venue.BINANCE, T0) is PermissionState.UNKNOWN
    for at in (T0, T0 + 30 * S, T0 + 60 * S, T0 + 90 * S):
        permissions.observe(Venue.BINANCE, FAILED, at)
    next_read = permissions.next_read_ns(Venue.BINANCE)
    assert next_read is not None
    assert next_read - (T0 + 90 * S) <= 30 * S
    permissions.observe(Venue.BINANCE, OFF, next_read)
    assert permissions.state(Venue.BINANCE, next_read) is PermissionState.OFF


def test_the_cadence_is_30s_for_2min_then_60s_until_1800s_then_900s() -> None:
    permissions = book()
    start = T0 + 100 * S
    permissions.observe(Venue.OKX, FAILED, start)
    assert permissions.next_read_ns(Venue.OKX) == start + 30 * S
    permissions.observe(Venue.OKX, FAILED, start + 120 * S)
    assert permissions.next_read_ns(Venue.OKX) == start + 180 * S
    permissions.observe(Venue.OKX, FAILED, start + 1_800 * S)
    assert permissions.next_read_ns(Venue.OKX) == start + 2_700 * S
    permissions.observe(Venue.OKX, OFF, start + 2_700 * S)
    assert permissions.next_read_ns(Venue.OKX) == start + 3_600 * S


def test_fake_okx_503_on_account_config_for_2h_blocks_only_okx_and_resumes() -> None:
    permissions = book()
    fake = FakeVenue(venue=Venue.OKX, permission_status=503)
    t = T0
    while t < T0 + 7_200 * S:
        t = permissions.next_read_ns(Venue.OKX) or t
        permissions.observe(Venue.OKX, classify(Venue.OKX, *fake.permission()), t)
        for venue in (Venue.BINANCE, Venue.BYBIT, Venue.KRAKEN):
            if permissions.due(venue, t):
                permissions.observe(venue, OFF, t)
    assert g2(permissions, Venue.OKX, t) is GuardCode.PERMISSION
    assert [g2(permissions, v, t) for v in (Venue.BINANCE, Venue.BYBIT, Venue.KRAKEN)] == [None] * 3
    fake.permission_status = 200
    permissions.observe(Venue.OKX, classify(Venue.OKX, *fake.permission()), t + S)
    assert g2(permissions, Venue.OKX, t + S) is None


def test_unknown_mails_once_after_3600s_and_every_6h_and_is_never_human_only() -> None:
    permissions = book()
    permissions.observe(Venue.BYBIT, REFUSED, T0 + S)
    mails: list[Notice] = []
    for minute in range(1, 60 * 13 + 2):
        notices = permissions.tick(T0 + minute * 60 * S)
        mails.extend(n for n in notices if "MAIL" in n.kind and n.venue is Venue.BYBIT)
    assert len(mails) == 3  # at 1 h, 7 h, 13 h of UNKNOWN
    permissions.observe(Venue.BYBIT, OFF, T0 + 13 * 3_600 * S)
    assert permissions.state(Venue.BYBIT, T0 + 13 * 3_600 * S) is PermissionState.OFF


def test_key_rejected_after_3600s_while_the_others_read_fine_and_clears_by_itself() -> None:
    permissions = book()
    notices: list[Notice] = []
    for minute in range(62):
        at = T0 + minute * 60 * S
        notices.extend(permissions.observe(Venue.BYBIT, REFUSED, at))
    assert any(n.kind == "KEY_REJECTED" and n.venue is Venue.BYBIT for n in notices)
    cleared = permissions.observe(Venue.BYBIT, OFF, T0 + 3_800 * S)
    assert any(n.kind == "KEY_REJECTED_CLEARED" for n in cleared)


def test_go_live_needs_a_fresh_off_read_on_every_connected_venue() -> None:
    permissions = book(kraken_connected=False)
    assert permissions.go_live_ready(T0 + S)
    assert not permissions.go_live_ready(T0 + NORMAL_NS + S)  # no fresh read
    permissions.observe(Venue.BYBIT, ON, T0 + S)
    assert not permissions.go_live_ready(T0 + 2 * S)


# --- the named mutations -----------------------------------------------------------------------


def test_mutation_unknown_is_not_latched_human_only() -> None:
    permissions = book()
    permissions.observe(Venue.OKX, REFUSED, T0 + S)
    permissions.observe(Venue.OKX, OFF, T0 + 2 * S)
    assert permissions.state(Venue.OKX, T0 + 2 * S) is PermissionState.OFF  # no START needed


def test_mutation_unknown_does_not_spread_to_all_venues() -> None:
    permissions = book()
    permissions.observe(Venue.OKX, REFUSED, T0 + S)
    assert permissions.state(Venue.BINANCE, T0 + S) is PermissionState.OFF
    assert g2(permissions, Venue.BINANCE, T0 + S) is None


def test_mutation_a_401_is_not_transient() -> None:
    permissions = book()
    permissions.observe(Venue.OKX, REFUSED, T0 + S)
    assert permissions.state(Venue.OKX, T0 + S) is PermissionState.UNKNOWN  # at once, not 1800 s
