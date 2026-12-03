"""Pairing and the device on sbox's side of web.sock (task SI8; ATK-13, ATK-10, PC2-04).

Owner document: .cache/si-design/PLAN.md 4.8 "Pairing" (a random 256-bit pre-pair token, a
non-secret XXX-XXX display id unique among pending requests, at most 3 pending, TTL 600 s, at
most 10 starts an hour per source, approval at the router terminal, pair.finish exchanges the
pre-pair cookie for the device cookie, sbox stores only sha256(cookie), renewal from a paired
device, 180 days) and 4.4 (pair.* are web.sock's only verbs without a device; sbox checks the
device itself and never returns header without a valid device; the phrase is never in any
sbox.sock answer). SI8 tests: pending-request flooding, approving a request from the wrong
source, pre-pair token replay or theft, the phrase never before the device cookie verifies.
"""

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path

from tests.safebox.approve.support import INSIDE, PHRASE, sbox_chain
from tests.safebox.consent.support import Book, book
from tests.safebox.gate.wirepeer import Peer, served
from trader_safebox.approve.pairing import (
    ALPHABET,
    PAIR_TTL_NS,
    PENDING_MAX,
    SOURCES,
    STARTS_PER_HOUR,
    Pairing,
)
from trader_safebox.consent.acts import CeilingsGet
from trader_safebox.consent.live import ROOT_WRAPPER
from trader_safebox.gate.peers import socket_policy
from trader_safebox.gate.web import DEVICE_TTL_NS, Devices
from trader_safebox.ledger import LedgerKind

PHONE = "10.77.0.2"
LAPTOP = "192.168.0.100"
CODE = re.compile(f"[{ALPHABET}]{{3}}-[{ALPHABET}]{{3}}")


def must(answer: Mapping[str, object] | None) -> dict[str, object]:
    assert answer is not None
    return dict(answer)


def pairing(b: Book) -> tuple[Pairing, Devices]:
    devices = Devices(b.path)
    return Pairing(b.path, devices, b.ledger, b.clock), devices


def security(b: Book) -> list[str]:
    return [str(fields["reason"]) for _, fields in b.ledger.rows(LedgerKind.SECURITY_EVENT)]


def root_args(p: Pairing, code: object) -> dict[str, object]:
    """The root wrapper's decision arguments: the code and its previewed request reference."""
    rows = must(p.list_root({}))["pending"]
    assert isinstance(rows, list)
    [row] = [row for row in rows if row["display_id"] == code]
    return {"display_id": code, "expected_ref": row["expected_ref"]}


def paired(p: Pairing, source: str = PHONE) -> tuple[str, str]:
    started = must(p.start({"source": source, "device": "iPhone Safari"}))
    code, pre = str(started["display_id"]), str(started["pre"])
    assert must(p.approve_root(root_args(p, code)))["decision"] == "APPROVED"
    return code, pre


def test_start_status_approve_and_finish_store_only_the_hash_of_each_token(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        started = must(p.start({"source": PHONE, "device": "iPhone Safari"}))
        assert set(started) == {"display_id", "pre", "ttl_s"}
        code, pre = str(started["display_id"]), str(started["pre"])
        assert CODE.fullmatch(code)
        assert started["ttl_s"] == 600
        assert len(pre) >= 43  # 256 random bits, url-safe base64
        assert must(p.status({"pre": pre})) == {"display_id": code, "state": "PENDING"}
        assert must(p.finish({"pre": pre, "source": PHONE})) == {"refused": "STATE"}
        root_rows = must(p.list_root({}))["pending"]
        assert isinstance(root_rows, list)
        assert len(root_rows) == 1
        reference = root_rows[0]["expected_ref"]
        assert re.fullmatch(r"prq_[0-9a-f]{16}", reference)
        assert must(p.list_root({})) == {
            "pending": [{"display_id": code, "source": PHONE, "device": "iPhone Safari",
                         "age_s": 0, "expected_ref": reference}]
        }  # fmt: skip
        decided = must(
            p.approve_root({"display_id": code.replace("-", "").lower(), "expected_ref": reference})
        )
        assert decided == {
            "decision": "APPROVED", "device": "iPhone Safari", "display_id": code,
            "source": PHONE,
        }  # fmt: skip
        assert must(p.status({"pre": pre}))["state"] == "APPROVED"
        finished = must(p.finish({"pre": pre, "source": PHONE}))
        cookie = str(finished["device"])
        assert finished == {"device": cookie, "label": "iPhone Safari"}
        assert devices.known(cookie, b.clock.now_utc_ns())
        stored = json.dumps(b.ledger.read("SELECT * FROM device"))
        stored += json.dumps(b.ledger.read("SELECT * FROM pair_request"))
        assert cookie not in stored
        assert pre not in stored
        assert hashlib.sha256(cookie.encode()).hexdigest() in stored
        assert hashlib.sha256(pre.encode()).hexdigest() in stored
        assert must(p.status({"pre": pre}))["state"] == "FINISHED"
        p.close()
        devices.close()


def test_a_replayed_pre_pair_token_is_refused_and_recorded(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        _, pre = paired(p)
        assert "device" in must(p.finish({"pre": pre, "source": PHONE}))
        assert must(p.finish({"pre": pre, "source": PHONE})) == {"refused": "PAIR"}
        assert must(p.finish({"pre": "forged-token-0123456789", "source": PHONE})) == {
            "refused": "PAIR"
        }
        assert security(b) == ["PAIR_REPLAY", "PAIR_REPLAY"]
        assert len(devices.listing(b.clock.now_utc_ns())) == 1
        p.close()
        devices.close()


def test_a_stolen_pre_pair_token_from_another_source_is_refused_and_voids_the_request(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        _, pre = paired(p, source=PHONE)
        assert must(p.finish({"pre": pre, "source": LAPTOP})) == {"refused": "PAIR"}
        assert security(b) == ["PAIR_THEFT"]
        assert must(p.status({"pre": pre}))["state"] == "REJECTED"
        assert must(p.finish({"pre": pre, "source": PHONE})) == {"refused": "STATE"}
        assert devices.listing(b.clock.now_utc_ns()) == []
        p.close()
        devices.close()


def test_a_stolen_pre_pair_token_used_while_pending_voids_the_request_before_its_approval(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        started = must(p.start({"source": PHONE, "device": "iPhone Safari"}))
        code, pre = str(started["display_id"]), str(started["pre"])
        previewed = root_args(p, code)
        assert must(p.finish({"pre": pre, "source": LAPTOP})) == {"refused": "PAIR"}
        assert security(b) == ["PAIR_THEFT"]
        assert must(p.status({"pre": pre}))["state"] == "REJECTED"
        assert must(p.list_root({})) == {"pending": []}
        # The owner's later approval finds nothing to approve, so the thief cannot race him.
        assert must(p.approve_root(previewed)) == {"refused": "UNKNOWN"}
        assert must(p.finish({"pre": pre, "source": PHONE})) == {"refused": "STATE"}
        assert must(p.finish({"pre": pre, "source": LAPTOP})) == {"refused": "PAIR"}
        assert security(b) == ["PAIR_THEFT", "PAIR_THEFT"]
        assert devices.listing(b.clock.now_utc_ns()) == []
        p.close()
        devices.close()


def test_a_request_from_a_source_outside_the_list_is_refused_and_writes_nothing(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        assert {PHONE, LAPTOP} == SOURCES
        for outsider in ("172.31.0.2", "10.77.0.3", "not-an-address", "::1"):
            assert must(p.start({"source": outsider, "device": "x"})) == {"refused": "SOURCE"}
        assert must(p.list_root({})) == {"pending": []}
        assert security(b) == ["PAIR_SOURCE"] * 4
        code, pre = paired(p, source=LAPTOP)
        assert must(p.finish({"pre": pre, "source": "172.31.0.2"})) == {"refused": "PAIR"}
        assert code
        p.close()
        devices.close()


def test_pending_request_flooding_is_capped_at_three_and_ten_starts_an_hour(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        codes = set()
        for _ in range(PENDING_MAX):
            codes.add(str(must(p.start({"source": PHONE, "device": "a"}))["display_id"]))
        assert len(codes) == PENDING_MAX  # unique among pending
        assert must(p.start({"source": LAPTOP, "device": "b"})) == {"refused": "CAP"}
        for code in codes:
            assert must(p.reject_root(root_args(p, code)))["decision"] == "REJECTED"
        for _ in range(STARTS_PER_HOUR - PENDING_MAX - 1):
            started = must(p.start({"source": PHONE, "device": "a"}))
            must(p.reject_root(root_args(p, started["display_id"])))
        assert "display_id" in must(p.start({"source": PHONE, "device": "a"}))  # the tenth
        b.clock.advance(PAIR_TTL_NS)  # the tenth expires; the hour has not passed
        assert must(p.start({"source": PHONE, "device": "a"})) == {"refused": "RATE"}
        assert "display_id" in must(p.start({"source": LAPTOP, "device": "b"}))  # per source
        b.clock.advance(3_600 * 10**9)
        assert "display_id" in must(p.start({"source": PHONE, "device": "a"}))
        assert security(b) == []  # flooding is limited, not a security event
        p.close()
        devices.close()


def test_a_request_expires_after_600_s_even_when_approved(tmp_path: Path) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        code, pre = paired(p)
        b.clock.advance(PAIR_TTL_NS)
        assert must(p.status({"pre": pre})) == {"display_id": code, "state": "EXPIRED"}
        assert must(p.finish({"pre": pre, "source": PHONE})) == {"refused": "STATE"}
        started = must(p.start({"source": PHONE, "device": "a"}))
        previewed = root_args(p, started["display_id"])
        b.clock.advance(PAIR_TTL_NS)
        assert must(p.approve_root(previewed)) == {"refused": "UNKNOWN"}
        p.close()
        devices.close()


def test_a_paired_device_approves_a_second_device_and_devices_expire_after_180_days(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        p, devices = pairing(b)
        _, pre = paired(p)
        first = str(must(p.finish({"pre": pre, "source": PHONE}))["device"])
        second = must(p.start({"source": LAPTOP, "device": "Windows Edge"}))
        view = must(p.view_devices({"section": "devices"}))
        assert view is not None
        assert view["pending"] == [
            {"display_id": second["display_id"], "source": LAPTOP, "device": "Windows Edge",
             "age_s": 0}
        ]  # fmt: skip
        listed = view["devices"]
        assert isinstance(listed, list)
        assert [d["label"] for d in listed] == ["iPhone Safari"]
        assert first not in json.dumps(view)
        assert must(p.device_add({"display_id": second["display_id"]}))["decision"] == "APPROVED"
        new = str(must(p.finish({"pre": second["pre"], "source": LAPTOP}))["device"])
        now = b.clock.now_utc_ns()
        assert devices.known(first, now)
        assert devices.known(new, now)
        removed = must(p.remove({"id": listed[0]["id"]}))
        assert removed == {"removed": True}
        assert not devices.known(first, now)
        assert must(p.remove({"id": listed[0]["id"]})) == {"removed": False}
        b.clock.advance(DEVICE_TTL_NS)
        assert not devices.known(new, b.clock.now_utc_ns())
        assert devices.listing(b.clock.now_utc_ns()) == []
        p.close()
        devices.close()


def ask(peer: Peer, verb: str, payload: Mapping[str, object]) -> dict[str, object] | None:
    return peer.ask(verb, payload)


def test_pairing_is_served_without_a_device_and_header_only_with_one(tmp_path: Path) -> None:
    with book(tmp_path) as b, sbox_chain(b) as chain:
        b.consent.set_phrase(PHRASE, actor=ROOT_WRAPPER)
        with served("web.sock", "sbweb", chain.handler) as sbweb:
            started = ask(sbweb, "pair.start", {"args": {"source": INSIDE, "device": "x y"}})
            assert started is not None
            assert CODE.fullmatch(str(started["display_id"]))
            header = ask(sbweb, "view", {"args": {"section": "header"}, "cookie": "forged"})
            assert header == {"refused": "DEVICE"}
            must(chain.pairing.approve_root(root_args(chain.pairing, started["display_id"])))
            finish = {"args": {"pre": started["pre"], "source": INSIDE}}
            cookie = str(ask(sbweb, "pair.finish", finish)["device"])  # type: ignore[index]
            header = ask(sbweb, "view", {"args": {"section": "header"}, "cookie": cookie})
            assert header == {"available": True, "phrase": PHRASE, "section": "header"}
        with served("web.sock", "sbweb", chain.handler) as sbweb:
            # a pairing verb never takes a cookie; a device verb never goes without one
            assert ask(sbweb, "pair.status", {"args": {"pre": "x"}, "cookie": cookie}) is None
        with served("web.sock", "sbweb", chain.handler) as sbweb:
            assert ask(sbweb, "view", {"args": {"section": "header"}}) is None
        assert security(b) == ["DEVICE_MISMATCH"]


def test_the_phrase_is_never_in_an_sbox_sock_answer_and_no_human_verb_is_there(
    tmp_path: Path,
) -> None:
    with book(tmp_path) as b:
        b.consent.set_phrase(PHRASE, actor=ROOT_WRAPPER)
        answer = CeilingsGet(b.consent)(None, {})  # type: ignore[arg-type]
        assert PHRASE not in json.dumps(answer, ensure_ascii=False)
        sbox = socket_policy("sbox.sock")
        verbs = set().union(*(peer.verbs for peer in sbox.peers.values()))
        assert verbs.isdisjoint({"view", "pair.start", "pair.status", "pair.finish",
                                 "device.add", "phrase.set"})  # fmt: skip
        web = socket_policy("web.sock").peers[1012].verbs
        assert {"pair.start", "pair.status", "pair.finish", "view", "device.add"} <= web
