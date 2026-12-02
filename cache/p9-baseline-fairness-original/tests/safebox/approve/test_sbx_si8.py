"""SI8 in sbox: the production composition of pairing, the device verbs and the view sections.

``sbx`` composes, when web.sock is served, sbox.db's device and pairing stores once per run:
web.sock serves pair.start, pair.status and pair.finish without a device and, after the device
check, his SI5/SI7 acts, device.add, device.remove and the sections header, numbers, approvals,
approval and devices; root.sock adds pair.list, pair.approve and pair.reject, where a malformed
request answers refused ARGS as mail.set does. These tests drive sbx's own composition helpers
(never the test rig ``sbox_chain``) over admitted leases: a start without a device, his approval
on root.sock, the finish, then the views and the device verbs of the paired device.
"""

import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.safebox.approve.support import PHRASE
from tests.safebox.consent.support import Book, book
from tests.safebox.gate.wirepeer import Peer, served
from trader_safebox.approve.fingerprints import FINGERPRINT_HEX, ApprovalKind, content_sha256
from trader_safebox.approve.pairing import PairingError
from trader_safebox.approve.views import NumbersView
from trader_safebox.consent.live import ROOT_WRAPPER
from trader_safebox.gate.rootsock import ROOT_SOCKET, root_verbs, serve_root
from trader_safebox.gate.server import ConnectionHandler
from trader_safebox.gate.stops import Stops, UnstableLatch
from trader_safebox.gate.web import WEB_SOCKET, DeviceError

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="sbx is the Linux entry point")
if sys.platform == "linux":
    from trader_safebox import sbx

PHONE = "10.77.0.2"
LAPTOP = "192.168.0.100"


def must(answer: Mapping[str, object] | None) -> dict[str, object]:
    assert answer is not None
    return dict(answer)


@contextmanager
def composed(b: Book) -> Iterator[tuple["sbx._WebStores", ConnectionHandler, ConnectionHandler]]:
    """sbx's own stores, web.sock handler and root.sock table over this book's sbox.db."""
    web = sbx._web_stores(b.path, ledger=b.ledger, clock=b.clock)
    try:
        seams = sbx.default_seams()
        handler = sbx._web_handler(
            web,
            seams=seams,
            stops=Stops(b.ledger, b.clock, book=b.consent),
            unstable=UnstableLatch(None, b.clock),
            consent=b.consent,
            ready=lambda _venue: False,
            ledger=b.ledger,
            clock=b.clock,
        )
        root = serve_root(sbx._root_table(seams, b.consent, web), b.clock)
        yield web, handler, root
    finally:
        web.close()


def start(sbweb: Peer, source: str = PHONE) -> tuple[str, str]:
    started = must(sbweb.ask("pair.start", {"args": {"source": source, "device": "iPhone Safari"}}))
    return str(started["display_id"]), str(started["pre"])


def approve(root: ConnectionHandler, code: str) -> None:
    with served("root.sock", "root", root) as wrapper:
        listing = must(wrapper.ask("pair.list", {}))
        rows = listing["pending"]
        assert isinstance(rows, list)
        assert [row["display_id"] for row in rows] == [code]
        args = {"display_id": code, "expected_ref": rows[0]["expected_ref"]}
        assert must(wrapper.ask("pair.approve", args))["decision"] == "APPROVED"


def pair(handler: ConnectionHandler, root: ConnectionHandler, source: str = PHONE) -> str:
    """A device paired end to end through the composed sockets; its cookie."""
    with served("web.sock", "sbweb", handler) as sbweb:
        code, pre = start(sbweb, source)
    approve(root, code)
    with served("web.sock", "sbweb", handler) as sbweb:
        assert must(sbweb.ask("pair.status", {"args": {"pre": pre}}))["state"] == "APPROVED"
        finish = must(sbweb.ask("pair.finish", {"args": {"pre": pre, "source": source}}))
    return str(finish["device"])


def view(sbweb: Peer, cookie: str, **args: object) -> dict[str, object]:
    return must(sbweb.ask("view", {"args": args, "cookie": cookie}))


def test_a_device_pairs_over_the_composed_sockets_and_reads_every_composed_section(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b, composed(b) as (_web, handler, root):
        b.consent.set_phrase(PHRASE, actor=ROOT_WRAPPER)
        with served("web.sock", "sbweb", handler) as sbweb:
            assert view(sbweb, "forged", section="header") == {"refused": "DEVICE"}
        cookie = pair(handler, root)
        with served("web.sock", "sbweb", handler) as sbweb:
            assert view(sbweb, cookie, section="header") == {
                "available": True,
                "phrase": PHRASE,
                "section": "header",
            }
            assert view(sbweb, cookie, section="numbers") == must(
                NumbersView(b.consent)({"section": "numbers"})
            )
            assert view(sbweb, cookie, section="approvals") == {
                "available": True,
                "items": [],
                "section": "approvals",
            }
            content = {"release": "a" * 64}
            approval_id = b.consent.open_approval(ApprovalKind.SB_RELEASE, content)
            item = view(sbweb, cookie, section="approval", approval_id=approval_id)
            assert item["available"] is True
            assert item["kind"] == "SB_RELEASE"
            assert item["content"] == content
            assert item["fingerprint"] == content_sha256(content)[:FINGERPRINT_HEX]
            listed = view(sbweb, cookie, section="approvals")["items"]
            assert [row["approval_id"] for row in listed] == [approval_id]  # type: ignore[attr-defined]
            # his SI7 consent acts are in the same device table (a stale page is refused)
            stale = {"args": {"numbers": {}, "version": -1}, "cookie": cookie}
            assert sbweb.ask("ceilings.save", stale) == {"refused": "STALE"}
            devices = view(sbweb, cookie, section="devices")
            assert devices["section"] == "devices"
            assert devices["pending"] == []
            assert len(devices["devices"]) == 1  # type: ignore[arg-type]


def test_a_paired_device_adds_and_removes_a_device_through_the_composed_device_verbs(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b, composed(b) as (web, handler, root):
        cookie = pair(handler, root)
        with served("web.sock", "sbweb", handler) as sbweb:
            code, pre = start(sbweb, LAPTOP)
        with served("web.sock", "sbweb", handler) as sbweb:
            added = must(sbweb.ask("device.add", {"args": {"display_id": code}, "cookie": cookie}))
            assert added["decision"] == "APPROVED"
            second = must(sbweb.ask("pair.finish", {"args": {"pre": pre, "source": LAPTOP}}))
        listing = web.devices.listing(b.clock.now_utc_ns())
        assert len(listing) == 2
        newest = max(int(str(row["id"])) for row in listing)
        with served("web.sock", "sbweb", handler) as sbweb:
            removed = sbweb.ask("device.remove", {"args": {"id": newest}, "cookie": cookie})
            assert removed == {"removed": True}
        assert not web.devices.known(second["device"], b.clock.now_utc_ns())
        assert web.devices.known(cookie, b.clock.now_utc_ns())


def test_root_sock_refuses_malformed_pairing_requests_with_args(tmp_path: Path) -> None:
    with (
        book(tmp_path) as b,
        composed(b) as (_web, _handler, root),
        served("root.sock", "root", root) as wrapper,
    ):
        assert wrapper.ask("pair.list", {"extra": 1}) == {"refused": "ARGS"}
        assert wrapper.ask("pair.approve", {"display_id": "not-a-code"}) == {"refused": "ARGS"}
        assert wrapper.ask("pair.reject", {}) == {"refused": "ARGS"}
        assert wrapper.ask("pair.approve", {"display_id": "ABC-DEF"}) == {"refused": "ARGS"}
        unknown = {"display_id": "ABC-DEF", "expected_ref": "prq_" + "0" * 16}
        assert wrapper.ask("pair.approve", unknown) == {"refused": "UNKNOWN"}
        assert wrapper.ask("pair.list", {}) == {"pending": []}


def test_root_sock_has_no_pairing_verbs_without_web_sock(tmp_path: Path) -> None:
    with book(tmp_path) as b, composed(b) as (web, _handler, _root):
        seams = sbx.default_seams()
        assert set(sbx._root_table(seams, b.consent, None)) == {"mail.set", "phrase.set"}
        served_table = set(sbx._root_table(seams, b.consent, web))
        assert served_table == {
            "mail.set",
            "phrase.set",
            "pair.list",
            "pair.approve",
            "pair.reject",
        }
        assert served_table <= root_verbs()


def test_a_verb_composed_twice_is_refused(tmp_path: Path) -> None:
    with book(tmp_path) as b, composed(b) as (web, _handler, _root):
        doubled = replace(sbx.default_seams(), root_handlers={"pair.list": lambda _args: {}})
        with pytest.raises(ValueError, match=r"^a verb composed twice$"):
            sbx._root_table(doubled, b.consent, web)
    with pytest.raises(ValueError, match=r"^a verb composed twice$"):
        sbx._unique({"view": 1}, {"halt": 2}, {"view": 3})


def test_web_sock_is_never_composed_without_its_stores(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        layout = SimpleNamespace(web_address=str(tmp_path / "web.sock"), attest_address=None)
        with pytest.raises(ValueError, match=r"^web\.sock without its stores$"):
            sbx._side_listeners(
                layout,  # type: ignore[arg-type]
                seams=sbx.default_seams(),
                stops=Stops(b.ledger, b.clock, book=b.consent),
                unstable=UnstableLatch(None, b.clock),
                consent=b.consent,
                ready=lambda _venue: False,
                ledger=b.ledger,
                clock=b.clock,
                pins=None,
                web=None,
            )
        unserved = SimpleNamespace(web_address=None, state=tmp_path)
        assert sbx._served_web_stores(unserved, ledger=b.ledger, clock=b.clock) is None  # type: ignore[arg-type]


def test_closing_the_stores_closes_both_connections(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        web = sbx._web_stores(b.path, ledger=b.ledger, clock=b.clock)
        web.close()
        with pytest.raises(PairingError, match=r"^pairing store unavailable$"):
            web.pairing.pending(b.clock.now_utc_ns())
        with pytest.raises(DeviceError, match=r"^device store unavailable$"):
            web.devices.listing(b.clock.now_utc_ns())


class _Io:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.stopped = 0

    def stop(self) -> None:
        self.stopped += 1
        if self.fail:
            raise RuntimeError("io stop failed")


def test_the_run_stop_closes_the_stores_after_the_venue_io_even_when_it_fails(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        for fail in (False, True):
            web = sbx._web_stores(b.path, ledger=b.ledger, clock=b.clock)
            io = _Io(fail=fail)
            if fail:
                with pytest.raises(RuntimeError, match=r"^io stop failed$"):
                    sbx._stop_run(None, io, web)  # type: ignore[arg-type]
            else:
                sbx._stop_run(None, io, web)  # type: ignore[arg-type]
            assert io.stopped == 1
            with pytest.raises(PairingError, match=r"^pairing store unavailable$"):
                web.pairing.pending(b.clock.now_utc_ns())
            with pytest.raises(DeviceError, match=r"^device store unavailable$"):
                web.devices.listing(b.clock.now_utc_ns())
        sbx._stop_run(None, _Io(), None)  # type: ignore[arg-type]  # no web.sock, nothing to close


def test_the_composed_listeners_serve_pairing_on_root_sock_and_web_sock(tmp_path: Path) -> None:
    with book(tmp_path) as b, composed(b) as (web, _handler, _root):
        layout = SimpleNamespace(
            gate_address=str(tmp_path / "sbox.sock"),
            root_address=str(tmp_path / "root.sock"),
            web_address=str(tmp_path / "web.sock"),
            attest_address=None,
            trust=tmp_path,
        )
        listeners = sbx._listeners(
            layout,  # type: ignore[arg-type]
            sbox=lambda _lease: None,
            seams=sbx.default_seams(),
            stops=Stops(b.ledger, b.clock, book=b.consent),
            unstable=UnstableLatch(None, b.clock),
            consent=b.consent,
            ready=lambda _venue: False,
            ledger=b.ledger,
            clock=b.clock,
            web=web,
        )
        names = [listener._name for listener in listeners]
        assert names == ["sbox.sock", ROOT_SOCKET, WEB_SOCKET]
        root, web_sock = listeners[1]._handler, listeners[2]._handler
        with served("root.sock", "root", root) as wrapper:
            assert wrapper.ask("pair.list", {}) == {"pending": []}
        with served("web.sock", "sbweb", web_sock) as sbweb:
            code, _pre = start(sbweb)
        with served("root.sock", "root", root) as wrapper:
            rows = must(wrapper.ask("pair.list", {}))["pending"]
            assert isinstance(rows, list)
            assert len(rows) == 1
            args = {"display_id": code, "expected_ref": rows[0]["expected_ref"]}
            assert must(wrapper.ask("pair.reject", args))["decision"] == "REJECTED"


def test_sbx_si8_pins_its_subject_constants() -> None:
    assert FINGERPRINT_HEX == 8
    assert ROOT_SOCKET == "root.sock"
    assert WEB_SOCKET == "web.sock"
