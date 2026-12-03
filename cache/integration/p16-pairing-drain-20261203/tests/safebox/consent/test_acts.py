"""SI7's acts on web.sock and sbox.sock's ceilings.get and mail.send, over the wire (task SI7).

web.sock admits only sbweb and checks the device first (SI5); here the SI7 handlers answer his
Save, GO LIVE, START, key.activate and recipient change, and the approvals bound to content.
sbox.sock's ceilings.get is the read-only mirror; mail.send refuses outside its closed schemas
with MAIL.SCHEMA and a SECURITY_EVENT. Bybit and OKX take part through the minimal loopback
fakes' key ids only (no venue IO is needed by these acts until MV11 and MV16).
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.safebox.consent.support import RELEASE, Book, book
from tests.safebox.consent.test_ceilings_consent import looser
from tests.safebox.gate.loopback import BYBIT_API, OKX_API
from tests.safebox.gate.wirepeer import Peer, lease_for, served
from trader_safebox.approve.fingerprints import (
    EXPIRY_NS,
    ApprovalError,
    ApprovalKind,
    fingerprint,
)
from trader_safebox.consent.acts import CeilingsGet, ConsentActs, MailSend
from trader_safebox.gate.stops import Stops, UnstableLatch
from trader_safebox.gate.web import Devices, WebActs, serve_web
from trader_safebox.ledger import LedgerKind
from trader_safebox.wire import Venue

COOKIE = "device-cookie-si7-0123456789abcdef"
BY, OK = Venue.BYBIT, Venue.OKX


def masked(api_key: str) -> str:
    """The masked key id the receipt carries (the loopback fakes' synthetic key ids)."""
    letters = "".join(ch for ch in api_key if ch.isalnum())
    return letters[:4] + "..." + letters[-4:]


class StagedKeys:
    """MV22's two-phase seam over the loopback fakes' key ids: venue -> first connect?"""

    def __init__(self, staged: dict[Venue, bool]) -> None:
        self._staged = staged

    def checked(self, venue: Venue) -> tuple[bool, str] | None:
        if venue not in self._staged:
            return None
        api = {BY: BYBIT_API, OK: OKX_API}.get(venue, "BNKEY0000ZZZZ")
        return self._staged[venue], masked(api)

    def swap(self, venue: Venue) -> None:
        del self._staged[venue]  # the staged key is now the active one

    def unswap(self, venue: Venue) -> None:
        raise AssertionError(venue)  # every commit succeeds here


@contextmanager
def page(b: Book, staged: dict[Venue, bool] | None = None) -> Iterator[Peer]:
    """sbweb on web.sock with a paired device; ``staged``: venue -> first connect?"""
    devices = Devices(b.path)
    devices.add(COOKIE, "iphone", b.clock.now_utc_ns())
    stops = Stops(b.ledger, b.clock, book=b.consent)
    acts = WebActs(stops, UnstableLatch(None, b.clock), pass_freeze=lambda: None)
    his = ConsentActs(
        b.consent,
        active=lambda: {BY, OK},
        release_sha256=lambda: RELEASE,
        activate=StagedKeys(dict(staged or {})),
    )
    handler = serve_web({**acts.handlers(), **his.handlers()}, devices, b.ledger, b.clock)
    try:
        with served("web.sock", "sbweb", handler) as sbweb:
            yield sbweb
    finally:
        devices.close()


def ask(sbweb: Peer, verb: str, args: Mapping[str, object]) -> dict[str, object] | None:
    return sbweb.ask(verb, {"args": args, "cookie": COOKIE})


def test_his_save_over_web_sock_applies_at_once_and_a_stale_page_is_refused(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b, page(b) as sbweb:
        assert ask(sbweb, "golive", {}) == {"halt": False, "live_on": True}
        stale = ask(sbweb, "ceilings.save", {"numbers": looser(), "version": 7})
        assert stale == {"refused": "STALE"}
        answer = ask(sbweb, "ceilings.save", {"numbers": looser(), "version": 1})
        assert answer is not None
        assert (answer["version"], answer["direction"], answer["live_on"]) == (2, "LOOSER", True)
        assert answer["sha256"] == b.consent.ceilings.current().sha256
        refused = ask(
            sbweb, "ceilings.save", {"numbers": looser({"LEVERAGE": "500"}), "version": 2}
        )
        assert refused == {"refused": "CEILINGS"}
        assert b.consent.ceilings.current().version == 2


def test_a_save_without_a_paired_device_changes_nothing(tmp_path: Path) -> None:
    with book(tmp_path) as b, page(b) as sbweb:
        answer = sbweb.ask(
            "ceilings.save",
            {"args": {"numbers": looser(), "version": 1}, "cookie": "a-stolen-cookie"},
        )
        assert answer == {"refused": "DEVICE"}
        assert b.consent.ceilings.current().version == 1
        reasons = [f["reason"] for _, f in b.ledger.rows(LedgerKind.SECURITY_EVENT)]
        assert reasons == ["DEVICE_MISMATCH"]


def test_bybit_and_okx_connect_start_stop_and_go_live_over_web_sock(tmp_path: Path) -> None:
    with book(tmp_path) as b, page(b, staged={BY: True, OK: True}) as sbweb:
        assert ask(sbweb, "key.activate", {"v": "KRAKEN"}) == {"refused": "KEY_NOT_CHECKED"}
        assert ask(sbweb, "key.activate", {"v": "BYBIT"}) == {
            "v": "BYBIT", "venue_switch": "STARTED",
        }  # fmt: skip
        assert ask(sbweb, "venue.stop", {"v": "OKX"}) == {"switch": "STOPPED", "v": "OKX"}
        assert ask(sbweb, "key.activate", {"v": "OKX"}) == {
            "v": "OKX", "venue_switch": "STOPPED",
        }  # fmt: skip  # his STOP before the connect survives it
        assert ask(sbweb, "golive", {}) == {"halt": False, "live_on": True}
        assert b.consent.switch_state(OK).value == "STOPPED"
        assert ask(sbweb, "start", {"v": "OKX"}) == {"halt": False, "started": 1, "v": "OKX"}
        assert b.consent.switch_state(OK).value == "STARTED"
        assert ask(sbweb, "halt", {}) == {"halted": True}
        assert ask(sbweb, "start", {"v": "ALL"}) == {"halt": True, "started": 0, "v": "ALL"}
        receipts = b.ledger.read(
            "SELECT fields FROM outbox WHERE template_id = 'RECEIPT_KEY' ORDER BY id"
        )
        assert [str(row[0]).count("...") for row in receipts] == [1, 1]
        assert all(BYBIT_API not in str(row[0]) for row in receipts)


def test_approvals_over_web_sock_are_bound_to_content_and_single_use(tmp_path: Path) -> None:
    content = {"release_sha256": "b" * 64, "summary_sha256": "c" * 64}
    with book(tmp_path) as b, page(b) as sbweb:
        approval_id = b.consent.open_approval(ApprovalKind.SB_RELEASE, content)
        shown = fingerprint(content)
        swapped = {**content, "release_sha256": "d" * 64}
        for args, reason in (
            ({"approval_id": "apv_forged", "content": content, "fingerprint": shown}, "FORGED"),
            ({"approval_id": approval_id, "content": swapped, "fingerprint": shown}, "CONTENT"),
            ({"approval_id": approval_id, "content": content, "fingerprint": "00000000"},
             "FINGERPRINT"),
        ):  # fmt: skip
            assert ask(sbweb, "sb.approve", args) == {"refused": "APPROVAL", "reason": reason}
        good = {"approval_id": approval_id, "content": content, "fingerprint": shown}
        assert ask(sbweb, "sb.approve", good) == {"decision": "APPROVED"}
        assert ask(sbweb, "sb.reject", good) == {"refused": "APPROVAL", "reason": "REPLAYED"}
        assert b.outbox_ids() == ["APPROVAL_NEEDED", "RECEIPT_APPROVAL"]


def test_his_recipient_change_needs_the_identity_first(tmp_path: Path) -> None:
    with book(tmp_path) as b, page(b) as sbweb:
        assert ask(sbweb, "mail.recipient.save", {"recipient": "him@example.org"}) == {
            "refused": "RECIPIENT"
        }
        b.consent.set_identity(
            sender="bot@example.com", recipient="him@example.org", smtp_host="smtp.example.com",
            smtp_port=587, actor="ROOT_WRAPPER",
        )  # fmt: skip
        assert ask(sbweb, "mail.recipient.save", {"recipient": "not an address"}) == {
            "refused": "RECIPIENT"
        }
        assert ask(sbweb, "mail.recipient.save", {"recipient": "him2@example.org"}) == {
            "version": 2
        }


# --- sbox.sock --------------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["core", "portal", "sictl", "deploy"])
def test_ceilings_get_is_the_read_only_mirror(tmp_path: Path, role: str) -> None:
    with book(tmp_path) as b:
        peer_end, lease = lease_for("sbox.sock", role)
        try:
            answer = CeilingsGet(b.consent)(lease, {})
            assert answer is not None
            assert answer["sha256"] == b.consent.ceilings.current().sha256
            assert answer["version"] == 1
            assert CeilingsGet(b.consent)(lease, {"numbers": looser()}) is None
        finally:
            peer_end.close()
            lease.close()
        assert b.consent.ceilings.current().version == 1


def test_mail_send_over_sbox_sock_refuses_with_mail_schema_and_a_security_event(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        peer_end, lease = lease_for("sbox.sock", "core")
        try:
            send = MailSend(b.consent, b.ledger)
            ok = send(lease, {"template_id": "AUTO_ROLLBACK",
                              "fields": {"trigger": "S1", "pause_min": 5}})  # fmt: skip
            assert ok is not None
            assert "queued" in ok
            refused = send(lease, {"template_id": "AUTO_ROLLBACK",
                                   "fields": {"trigger": "S1", "pause_min": 5,
                                              "to": "x@example.com"}})  # fmt: skip
            assert refused == {"refused": "MAIL.SCHEMA"}
            assert send(lease, {"template_id": "AUTO_ROLLBACK"}) is None
        finally:
            peer_end.close()
            lease.close()
        events = [f for _, f in b.ledger.rows(LedgerKind.SECURITY_EVENT)]
        assert events == [{"reason": "MAIL_SCHEMA", "socket": "sbox.sock", "verb": "mail.send"}]


def test_approvals_expire_and_at_most_5_open_with_1_normal_and_1_urgent_release(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        first = b.consent.open_approval(ApprovalKind.SB_RELEASE, {"n": 1})
        with pytest.raises(ApprovalError) as capped:
            b.consent.open_approval(ApprovalKind.SB_RELEASE, {"n": 2})
        assert capped.value.reason == "CAP"
        b.consent.open_approval(ApprovalKind.SB_RELEASE_URGENT, {"n": 3})
        with pytest.raises(ApprovalError):
            b.consent.open_approval(ApprovalKind.SB_RELEASE_URGENT, {"n": 4})
        for n in (5, 6, 7):
            b.consent.open_approval(ApprovalKind.CHARTER_CORE, {"n": n})
        with pytest.raises(ApprovalError):
            b.consent.open_approval(ApprovalKind.ACCOUNT_CHANGE, {"n": 8})  # the 6th open
        b.clock.advance(EXPIRY_NS)
        with pytest.raises(ApprovalError) as expired:
            b.consent.decide_approval(
                first, content={"n": 1}, shown_fingerprint=fingerprint({"n": 1}), approve=True,
                peer="sbweb",
            )  # fmt: skip
        assert expired.value.reason == "EXPIRED"
        b.consent.open_approval(ApprovalKind.SB_RELEASE, {"n": 9})  # expired items free a slot
