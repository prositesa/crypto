"""The safe-box page served by sbweb over TLS (task SI8; PC2-04, PC2-05, ATK-08, ATK-13).

Owner document: .cache/si-design/PLAN.md task SI8 tests: refused are a POST from the portal
origin, cross-origin, framed, without CSRF, a replayed approval, a source address outside the
list and a wrong Host; portal-origin POSTs to /pair/* (never counted against him); no GET changes
state; the phrase never appears before the device cookie verifies; every section of 4.8 renders
from view alone; and 4.8 (the device check is sbox's, the cookies are HttpOnly, Secure,
SameSite=Strict; frame-ancestors 'none'), 4.13 step 2 (no AI prose on an approval card) and the
server rules of 4.8 (16 connections, 5 s head, 10 s idle, oldest-idle eviction, the handshake off
the accept path, long verbs never in front of STOP).
"""

import socket
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.safebox.approve.support import (
    GOOD,
    INSIDE,
    NEW_DEVICE,
    OUTSIDE,
    PHRASE,
    PORTAL_ORIGIN,
    PRE,
    UA_PHONE,
    FakeSbox,
    Reply,
    Served,
    Tls,
    args_body,
    connection,
    device_post,
    fetch,
    lease_connector,
    make_tls,
    meta_csrf,
    post_headers,
    sbox_chain,
    seconds,
    send,
    serving,
    set_cookies,
)
from tests.safebox.consent.support import book
from trader_safebox.approve import web
from trader_safebox.approve.fingerprints import ApprovalKind
from trader_safebox.consent.live import ROOT_WRAPPER

DEVICE = f"{web.DEVICE_COOKIE}={GOOD}"
STATE_VERBS = web.ACT_VERBS | {"pair.start", "pair.finish"}


@pytest.fixture(scope="module")
def tls(tmp_path_factory: pytest.TempPathFactory) -> Tls:
    return make_tls(tmp_path_factory.mktemp("tls"))


@pytest.fixture
def sbox() -> FakeSbox:
    return FakeSbox()


@pytest.fixture
def page(sbox: FakeSbox, tls: Tls) -> Iterator[Served]:
    with serving(sbox, tls) as served:
        yield served


def refused(reply: Reply, status: int, code: str) -> None:
    assert (reply.status, reply.json()) == (status, {"refused": code})


def closed_by_peer(sock: socket.socket) -> bool:
    try:
        return sock.recv(1) == b""
    except ConnectionResetError:
        return True


def raw_head(port: int, tls: Tls, head: bytes) -> bytes:
    with (
        socket.create_connection((INSIDE, port), timeout=5) as raw,
        tls.client.wrap_socket(raw, server_hostname=INSIDE) as stream,
    ):
        stream.sendall(head)
        return stream.recv(4096)


def asked(sbox: FakeSbox) -> list[tuple[str, str]]:
    """(section, venue or approval id) of every view call."""
    found = []
    for _, payload in sbox.calls:
        args = payload["args"]
        assert isinstance(args, dict)
        found.append((str(args["section"]), str(args.get("v", args.get("approval_id", "")))))
    return sorted(found)


def button(verb: str, v: str) -> str:
    return f'data-verb="{verb}" data-args="{{&quot;v&quot;:&quot;{v}&quot;}}"'


# --- refusals -----------------------------------------------------------------------------------


def test_a_post_from_the_portal_origin_or_another_origin_reaches_no_sbox(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    for origin in (PORTAL_ORIGIN, "https://172.31.2.2:8443", "null", "https://evil.example"):
        refused(device_post(page, tls, "halt", {}, Origin=origin), 403, "ORIGIN")
    refused(device_post(page, tls, "halt", {}, **{"Sec-Fetch-Site": "cross-site"}), 403, "ORIGIN")
    refused(device_post(page, tls, "halt", {}, **{"Sec-Fetch-Site": "same-site"}), 403, "ORIGIN")
    headers = post_headers(cookie=DEVICE, csrf=page.page.csrf("device", GOOD))
    del headers["Origin"]
    refused(fetch(page.port, tls, "POST", "/act/halt", headers=headers, body=b'{"args":{}}'),
            403, "ORIGIN")  # fmt: skip
    assert sbox.calls == []


def test_portal_origin_posts_to_pair_are_refused_and_never_counted(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    for path in ("/pair/start", "/pair/finish"):
        headers = post_headers(cookie=f"{web.PRE_COOKIE}={PRE}", origin=PORTAL_ORIGIN)
        refused(fetch(page.port, tls, "POST", path, headers=headers, body=args_body({})),
                403, "ORIGIN")  # fmt: skip
        refused(fetch(page.port, tls, "POST", path, headers=headers, body=args_body({}),
                      source=OUTSIDE), 403, "SOURCE")  # fmt: skip
        wrong_type = {**post_headers(), "Content-Type": "text/plain"}
        refused(fetch(page.port, tls, "POST", path, headers=wrong_type, body=args_body({})),
                415, "JSON")  # fmt: skip
    assert sbox.calls == []


def test_framed_requests_are_refused_and_every_answer_forbids_framing(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    for destination in ("iframe", "frame", "embed", "object"):
        framed = fetch(
            page.port, tls, "GET", "/", headers={"Cookie": DEVICE, "Sec-Fetch-Dest": destination}
        )
        refused(framed, 403, "FRAMED")
        refused(device_post(page, tls, "halt", {}, **{"Sec-Fetch-Dest": destination}),
                403, "FRAMED")  # fmt: skip
    assert sbox.calls == []
    answers = [
        fetch(page.port, tls, "GET", "/", headers={"Cookie": DEVICE}),
        fetch(page.port, tls, "GET", "/pair"),
        fetch(page.port, tls, "GET", "/static/app.js"),
        fetch(page.port, tls, "GET", "/nothing"),
        device_post(page, tls, "halt", {}),
        fetch(page.port, tls, "GET", "/", source=OUTSIDE),
    ]
    for reply in answers:
        (policy,) = reply.header("Content-Security-Policy")
        assert "frame-ancestors 'none'" in policy
        assert "script-src 'self'" in policy
        assert "default-src 'none'" in policy
        assert reply.header("X-Frame-Options") == ["DENY"]
        assert reply.header("Cache-Control") == ["no-store"]


def test_a_post_without_or_with_a_wrong_csrf_token_is_refused(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    headers = post_headers(cookie=DEVICE)
    refused(fetch(page.port, tls, "POST", "/act/halt", headers=headers, body=b'{"args":{}}'),
            403, "CSRF")  # fmt: skip
    other = page.page.csrf("device", "another-device-cookie-0123456789")
    refused(device_post(page, tls, "halt", {}, **{"X-CSRF-Token": other}), 403, "CSRF")
    pre_token = page.page.csrf("pre", GOOD)  # a token of the other kind
    refused(device_post(page, tls, "halt", {}, **{"X-CSRF-Token": pre_token}), 403, "CSRF")
    assert sbox.calls == []


def test_a_wrong_host_and_a_source_outside_the_list_are_refused(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    for host in ("172.31.0.2:8443", "172.31.2.2", "evil.example", "127.0.0.1"):
        refused(fetch(page.port, tls, "GET", "/", headers={"Cookie": DEVICE}, host=host),
                421, "HOST")  # fmt: skip
        headers = post_headers(cookie=DEVICE, csrf=page.page.csrf("device", GOOD))
        reply = fetch(page.port, tls, "POST", "/act/halt", headers=headers,
                      body=args_body({}), host=host)  # fmt: skip
        refused(reply, 421, "HOST")
    refused(device_post(page, tls, "halt", {}, source=OUTSIDE), 403, "SOURCE")
    refused(fetch(page.port, tls, "GET", "/", headers={"Cookie": DEVICE}, source=OUTSIDE),
            403, "SOURCE")  # fmt: skip
    refused(fetch(page.port, tls, "GET", "/pair/status", source=OUTSIDE), 403, "SOURCE")
    assert sbox.calls == []


def test_malformed_bodies_and_heads_are_refused_before_sbox(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    refused(device_post(page, tls, "halt", {"x": 1.5}), 400, "ARGS")  # no floats on web.sock
    headers = post_headers(cookie=DEVICE, csrf=page.page.csrf("device", GOOD))
    for body in (b"[]", b'{"args":{},"more":1}', b"not json", b'{"args":[]}'):
        refused(fetch(page.port, tls, "POST", "/act/halt", headers=headers, body=body),
                400, "ARGS")  # fmt: skip
    refused(device_post(page, tls, "gate.write", {}), 404, "VERB")
    refused(device_post(page, tls, "view", {"section": "header"}), 404, "VERB")
    host = web.PAGE_HOST.encode()
    big = b"POST /act/halt HTTP/1.1\r\nHost: " + host + b"\r\nContent-Length: 99999\r\n\r\n"
    assert raw_head(page.port, tls, big).startswith(b"HTTP/1.1 413 ")
    chunked = (
        b"POST /act/halt HTTP/1.1\r\nHost: " + host + b"\r\nTransfer-Encoding: chunked\r\n\r\n"
    )
    assert raw_head(page.port, tls, chunked).startswith(b"HTTP/1.1 411 ")
    twice = b"GET / HTTP/1.1\r\nHost: a\r\nHost: " + host + b"\r\n\r\n"
    assert raw_head(page.port, tls, twice).startswith(b"HTTP/1.1 400 ")
    assert sbox.calls == []


# --- GET never changes state ----------------------------------------------------------------------


def test_no_get_changes_state(page: Served, tls: Tls, sbox: FakeSbox) -> None:
    headers = {
        **post_headers(cookie=f"{DEVICE}; {web.PRE_COOKIE}={PRE}",
                       csrf=page.page.csrf("device", GOOD)),
    }  # fmt: skip
    paths = [
        "/", "/pair", "/pair/status", "/view/numbers", "/view/venue?v=BINANCE",
        "/view/golive_package", "/view/header", "/static/app.js", "/static/app.css", "/x",
        "/pair/start", "/pair/finish", *(f"/act/{verb}" for verb in sorted(web.ACT_VERBS)),
    ]  # fmt: skip
    for path in paths:
        reply = fetch(page.port, tls, "GET", path, headers=headers, body=args_body({"v": "ALL"}))
        if path.startswith("/act/") or path in {"/pair/start", "/pair/finish"}:
            refused(reply, 405, "METHOD")
    for method in ("PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"):
        reply = fetch(page.port, tls, method, "/act/halt", headers=headers, body=b'{"args":{}}')
        assert reply.status == 405
    assert sbox.calls
    assert set(sbox.verbs()) <= {"view", "pair.status"}
    assert set(sbox.verbs()).isdisjoint(STATE_VERBS)


# --- the phrase, the device check -----------------------------------------------------------------


def test_the_phrase_appears_only_after_the_device_cookie_verifies(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    pair = fetch(page.port, tls, "GET", "/pair", headers={"Cookie": DEVICE})
    assert pair.status == 200
    assert PHRASE not in pair.text
    no_cookie = fetch(page.port, tls, "GET", "/")
    assert (no_cookie.status, no_cookie.header("Location")) == (303, ["/pair"])
    assert sbox.calls == []
    forged = fetch(page.port, tls, "GET", "/", headers={"Cookie": f"{web.DEVICE_COOKIE}=forged"})
    assert (forged.status, forged.header("Location")) == (303, ["/pair"])
    assert PHRASE not in forged.text
    assert "Max-Age=0" in set_cookies(forged)[web.DEVICE_COOKIE]
    assert sbox.calls == [("view", {"args": {"section": "header"}, "cookie": "forged"})]
    good = fetch(page.port, tls, "GET", "/", headers={"Cookie": DEVICE})
    assert good.status == 200
    assert f"عبارتك: <strong>{PHRASE}</strong>" in good.text
    assert good.text.index(PHRASE) < good.text.index('id="sec-')
    status = fetch(page.port, tls, "GET", "/pair/status",
                   headers={"Cookie": f"{web.PRE_COOKIE}={PRE}"})  # fmt: skip
    assert PHRASE not in status.text


def test_the_device_check_is_sbox_s_and_the_raw_cookie_reaches_it(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    stranger = "stolen-cookie-0123456789abcdef0123"
    reply = device_post(page, tls, "halt", {}, cookie=stranger)
    assert reply.status == 401
    assert reply.json() == {"refused": "DEVICE"}
    assert "Max-Age=0" in set_cookies(reply)[web.DEVICE_COOKIE]
    assert sbox.calls == [("halt", {"args": {}, "cookie": stranger})]
    reply = device_post(page, tls, "venue.stop", {"v": "ALL"})
    assert reply.json() == {"done": "venue.stop"}
    assert sbox.calls[-1] == ("venue.stop", {"args": {"v": "ALL"}, "cookie": GOOD})
    refused(fetch(page.port, tls, "POST", "/act/halt", headers=post_headers(), body=b'{"args":{}}'),
            401, "DEVICE")  # fmt: skip


# --- pairing through the page ---------------------------------------------------------------------


def test_pairing_through_the_page_sets_strict_cookies_and_shows_no_token(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    headers = {**post_headers(), "User-Agent": UA_PHONE}
    started = fetch(page.port, tls, "POST", "/pair/start", headers=headers, body=args_body({}))
    assert started.status == 200
    body = started.json()
    assert body == {"csrf": page.page.csrf("pre", PRE), "display_id": "ABC-DEF", "ttl_s": 600}
    assert PRE not in started.text
    assert sbox.calls == [("pair.start", {"args": {"device": "iPhone Safari", "source": INSIDE}})]
    pre_cookie = set_cookies(started)[web.PRE_COOKIE]
    assert pre_cookie == (
        f"{web.PRE_COOKIE}={PRE}; Max-Age=600; Path=/; Secure; HttpOnly; SameSite=Strict"
    )
    jar = f"{web.PRE_COOKIE}={PRE}"
    status = fetch(page.port, tls, "GET", "/pair/status", headers={"Cookie": jar})
    assert status.json() == {"display_id": "ABC-DEF", "state": "APPROVED"}
    no_csrf = fetch(page.port, tls, "POST", "/pair/finish", headers=post_headers(cookie=jar),
                    body=args_body({}))  # fmt: skip
    refused(no_csrf, 403, "CSRF")
    with_csrf = post_headers(cookie=jar, csrf=str(body["csrf"]))
    finish = fetch(page.port, tls, "POST", "/pair/finish", headers=with_csrf, body=args_body({}))
    assert (finish.status, finish.json()) == (200, {"paired": True})
    assert NEW_DEVICE not in finish.text
    cookies = set_cookies(finish)
    assert cookies[web.DEVICE_COOKIE] == (
        f"{web.DEVICE_COOKIE}={NEW_DEVICE}; Max-Age=15552000; Path=/; Secure; HttpOnly; "
        "SameSite=Strict"
    )
    assert cookies[web.PRE_COOKIE].startswith(f"{web.PRE_COOKIE}=; Max-Age=0;")
    assert sbox.verbs() == ["pair.start", "pair.status", "pair.finish"]
    assert sbox.calls[-1] == ("pair.finish", {"args": {"pre": PRE, "source": INSIDE}})
    pair_page = fetch(page.port, tls, "GET", "/pair", headers={"Cookie": jar})
    assert meta_csrf(pair_page.text) == body["csrf"]


# --- every section from view alone; the approval card ------------------------------------------


def test_every_section_of_4_8_renders_from_view_alone(
    page: Served, tls: Tls, sbox: FakeSbox
) -> None:
    reply = fetch(page.port, tls, "GET", "/", headers={"Cookie": DEVICE})
    assert reply.status == 200
    text = reply.text
    assert set(sbox.verbs()) == {"view"}
    assert asked(sbox) == sorted(
        [("header", ""), ("golive_package", ""), ("numbers", ""), ("approvals", ""),
         ("devices", ""), ("touchpoints", ""), ("canary", ""), ("gap", ""),
         ("approval", "apv_0011223344556677")]
        + [("venue", venue) for venue in web.VENUES]
    )  # fmt: skip
    for marker in (
        "MARK-RISK-0.5%", "MARK-BAL-1520", "MARK-NUM-LEV-5", "MARK-FACT-files", "MARK-VENDOR",
        "MARK-DEV-iPhone", "MARK-PEND-Android", "MARK-TOUCH-visit-1", "MARK-BUDGET-approvals",
        "MARK-CANARY-r42", "MARK-GAP-120", "MARK-SWITCH", "MARK-EQ-990", "MARK-TRIP-LIQ",
    ):  # fmt: skip
        assert marker in text, marker
    for section in ("protect", "approvals", "golive_package", "venue", "gap", "numbers", "keys",
                    "manual", "pipeline", "devices", "touchpoints"):  # fmt: skip
        assert f'id="sec-{section}"' in text, section
    for verb in ("halt", "si.freeze", "release.rollback_parent", "golive", "start", "venue.stop",
                 "resume", "others_fine", "key.generate", "key.check", "key.selftest",
                 "key.activate", "key.cancel", "key.disconnect", "si.unfreeze", "sb.approve",
                 "sb.reject", "device.add", "device.remove"):  # fmt: skip
        assert f'data-verb="{verb}"' in text, verb
    # START sits next to STOP, per venue and for ALL (readme :161)
    assert text.index(button("start", "ALL")) < text.index(button("venue.stop", "ALL"))
    # T <= 0: START is disabled until he saves a new reference capital or deposits (CA-30)
    assert button("start", "BINANCE") not in text
    assert button("venue.stop", "BINANCE") in text
    assert meta_csrf(text) == page.page.csrf("device", GOOD)
    assert "<script" not in text.replace('<script src="/static/app.js" defer></script>', "")
    assert " style=" not in text


def test_a_value_that_looks_like_a_template_slot_is_shown_as_text(tls: Tls) -> None:
    sbox = FakeSbox()
    sbox.views["header"] = {
        "available": True,
        "phrase": "{{sections}} {{csrf}}",
        "section": "header",
    }
    sbox.views["touchpoints"]["items"] = [{"kind": "<b>x</b>", "act": "{{phrase}}", "next": "1"}]
    with serving(sbox, tls) as served:
        text = fetch(served.port, tls, "GET", "/", headers={"Cookie": DEVICE}).text
    assert "عبارتك: <strong>{{sections}} {{csrf}}</strong>" in text
    assert text.count('id="sec-protect"') == 1
    assert "<td>{{phrase}}</td>" in text
    assert "&lt;b&gt;x&lt;/b&gt;" in text


def test_a_section_that_sbox_does_not_answer_is_shown_as_not_available(
    tls: Tls,
) -> None:
    sbox = FakeSbox()
    for section in ("golive_package", "numbers", "devices", "touchpoints", "gap", "venue"):
        sbox.views[section] = {"available": False, "section": section}
    with serving(sbox, tls) as served:
        text = fetch(served.port, tls, "GET", "/", headers={"Cookie": DEVICE}).text
    assert text.count("غير متاح بعد") == 5 + len(web.VENUES)
    assert "MARK-NUM-LEV-5" not in text
    assert '<button type="button" class="go" disabled>GO LIVE</button>' not in text


def test_an_approval_card_shows_no_ai_prose(page: Served, tls: Tls) -> None:
    text = fetch(page.port, tls, "GET", "/", headers={"Cookie": DEVICE}).text
    for prose in ("AI-SUMMARY", "AI-RECOMMEND", "AI-BANNER", "AI-NOTE", "التوصية",
                  "لا يوسّع أي صلاحية للبوت"):  # fmt: skip
        assert prose not in text
    card = text[text.index('<article class="approval"') : text.index("</article>")]
    assert "1a2b3c4d" in card
    assert "apv_0011223344556677" in card
    assert web.REVIEW_TAG in card
    for line in web.CARD_LINES:
        assert line in card


def test_a_replayed_approval_is_refused_through_the_page(tmp_path: Path, tls: Tls) -> None:
    with book(tmp_path) as b, sbox_chain(b) as chain:
        b.consent.set_phrase(PHRASE, actor=ROOT_WRAPPER)
        cookie = "paired-device-cookie-si8-0123456789"
        chain.devices.add(cookie, "iPhone", b.clock.now_utc_ns())
        content = {"bundle_sha256": "ef" * 32, "sv": "sb-1.0.4"}
        approval_id = b.consent.open_approval(ApprovalKind.SB_RELEASE, content)
        link = web.SboxLink(lease_connector(chain.handler))
        with serving(link, tls) as served:
            jar = f"{web.DEVICE_COOKIE}={cookie}"
            text = fetch(served.port, tls, "GET", "/", headers={"Cookie": jar}).text
            assert PHRASE in text
            assert approval_id in text
            shown = _fingerprint(text, approval_id)
            assert len(shown) == 8
            args = {"approval_id": approval_id, "content": content, "fingerprint": shown}
            first = device_post(served, tls, "sb.approve", args, cookie=cookie)
            assert first.json() == {"decision": "APPROVED"}
            again = device_post(served, tls, "sb.approve", args, cookie=cookie)
            assert again.json() == {"reason": "REPLAYED", "refused": "APPROVAL"}
            other = device_post(served, tls, "sb.reject", args, cookie=cookie)
            assert other.json() == {"reason": "REPLAYED", "refused": "APPROVAL"}


def _fingerprint(text: str, approval_id: str) -> str:
    card = text[text.index(f'id="approval-{approval_id}"') :]
    marker = "<span>البصمة</span><b>"
    start = card.index(marker) + len(marker)
    return card[start : card.index("</b>", start)]


# --- the server rules (PC2-05) ------------------------------------------------------------------


def test_a_long_verb_never_holds_stop_back(tls: Tls) -> None:
    sbox = FakeSbox(delays={"key.check": 3.0})
    with serving(sbox, tls) as served:
        slow: list[Reply] = []
        worker = threading.Thread(
            target=lambda: slow.append(device_post(served, tls, "key.check", {"v": "OKX"}))
        )
        worker.start()
        deadline = seconds() + 5
        while "key.check" not in sbox.verbs() and seconds() < deadline:
            threading.Event().wait(0.01)
        assert "key.check" in sbox.verbs()
        began = seconds()
        stop = device_post(served, tls, "halt", {})
        assert seconds() - began < 1.0
        assert stop.json() == {"done": "halt"}
        worker.join(10)
        assert slow[0].json() == {"done": "key.check"}


def test_the_oldest_idle_connection_is_closed_to_admit_a_new_one(tls: Tls) -> None:
    with serving(FakeSbox(), tls, max_connections=3) as served:
        idle = [connection(served.port, tls) for _ in range(3)]
        for conn in idle:
            assert send(conn, "GET", "/static/app.css").status == 200
        assert served.open_connections() == 3
        assert fetch(served.port, tls, "GET", "/pair").status == 200
        # the two newer ones are still served (asked first: after a failed TLS write the
        # client thread's OpenSSL state reports a stale EPIPE on the next socket's read)
        assert send(idle[2], "GET", "/static/app.css").status == 200
        assert send(idle[1], "GET", "/static/app.css").status == 200
        try:
            send(idle[0], "GET", "/static/app.css")
        except OSError:  # the oldest idle one was closed (RemoteDisconnected is one too)
            evicted = True
        else:
            evicted = False
        assert evicted
        for conn in idle:
            conn.close()


def test_idle_and_silent_connections_are_closed(tls: Tls) -> None:
    with serving(FakeSbox(), tls, idle_s=0.5, head_s=0.5, handshake_s=0.5) as served:
        conn = connection(served.port, tls)
        assert send(conn, "GET", "/static/app.css").status == 200
        threading.Event().wait(1.5)
        assert served.open_connections() == 0
        conn.close()
        # a TLS connection that never sends a head, and a TCP connect that never says hello
        with (
            socket.create_connection((INSIDE, served.port), timeout=5) as raw,
            tls.client.wrap_socket(raw, server_hostname=INSIDE) as quiet,
        ):
            assert closed_by_peer(quiet)
        with socket.create_connection((INSIDE, served.port), timeout=5) as silent:
            assert closed_by_peer(silent)


def test_silent_tcp_connects_do_not_stall_a_request(tls: Tls) -> None:
    with serving(FakeSbox(), tls) as served:
        silent = [socket.create_connection((INSIDE, served.port), timeout=5) for _ in range(4)]
        try:
            began = seconds()
            assert fetch(served.port, tls, "GET", "/pair").status == 200
            assert seconds() - began < 2.0
        finally:
            for sock in silent:
                sock.close()


def test_the_entry_defaults_are_the_plan_s_numbers() -> None:
    assert (web.MAX_CONNECTIONS, web.HANDSHAKE_S, web.HEAD_S, web.IDLE_S) == (16, 5.0, 5.0, 10.0)
    assert web.STACK_BYTES == 1024 * 1024
    assert (web.PAGE_ORIGIN, web.PAGE_HOST, web.PORT) == (
        "https://172.31.2.2:844", "172.31.2.2:844", 844,
    )  # fmt: skip
    assert frozenset({"10.77.0.2", "192.168.0.100"}) == web.SOURCES
    assert web.Config().sources == web.SOURCES
    assert web.WEB_SOCK == "/run/sbox-local/web.sock"
    assert web.DEVICE_MAX_AGE_S == 180 * 86_400
    assert web.PRE_MAX_AGE_S == 600
    assert web.DEVICE_COOKIE.startswith("__Host-")
    assert web.PRE_COOKIE.startswith("__Host-")
