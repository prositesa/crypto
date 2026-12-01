"""One explicit real-Chromium Claude callback case; ordinary Linux fixture DATA only.

No provider navigation, provider call, real sign-in, credential, production UID or
native phase acceptance. This nondefault filename runs only via its closed gate case.
"""
from __future__ import annotations

import asyncio
import json
import socket
import sys
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest
import uvicorn

from tests.browser.cdp import WAIT, chromium, finish
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate
from tests.unit.brain import test_admin_accounts as accounts
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel
from tests.unit.dash import test_http_reads as reads
from tests.unit.dash.test_app import resource_runtime
from tests.unit.service import brain_status_fixture as status_data
from trader_dash import app
from trader_dash.security import PortalSecurity
from trader_domain import brain_adminwire as aw
from trader_domain.brain_wire import BrainReason, CallOutcome, LinkVerb, SignInStart, SignInState
from trader_domain.portal_security import PortalRequestPolicy

if TYPE_CHECKING:
    from pathlib import Path
    from trader_domain.clock import ManualClock
    from trader.sys.service.server import PeerIdentity, PeerSocket


def test_real_chromium_claude_callbacks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asyncio.run(_run(tmp_path, monkeypatch))


async def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for known in (False, True):
        root = tmp_path / ("known-reset" if known else "unknown-reset")
        root.mkdir(mode=0o700)
        await _case(root, monkeypatch, known=known)


async def _case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, known: bool) -> None:
    status_root = status_data.provision_owned_status_files(tmp_path, monkeypatch)
    tls = make_server_certificate(tmp_path, "browser", make_ca(tmp_path, "browser"), loopback_names())
    async with reads.http_data(tmp_path, monkeypatch) as original:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            security = PortalSecurity(original.custody, PortalRequestPolicy(
                host=f"127.0.0.1:{port}", allowed_clients=("127.0.0.1",)))
            value = replace(original, security=security)
            portal = resource_runtime(value)
            native = value.native
            clock = cast("ManualClock", native.runtime.clock)
            server = None
            try:
                producer, controller = status_data.bind_owner(
                    native.runtime, accounts.model_base(), native.files, status_root)
                channel = Channel(native.journal)
                connected = await producer.connect(channel, account=native.account)
                await native.runtime.start()

                async def quota(current: status_data.CompletedData, index: int, until: int | None) -> None:
                    job = current.probe(clock, index)
                    future = native.runtime.submit(job)
                    async with asyncio.timeout(WAIT):
                        frame = await channel.sent.get()
                        assert frame.verb is LinkVerb.PROBE_CANARY
                        result = current.answer(clock, job, outcome=CallOutcome.ABSTAIN,
                            reason=BrainReason.QUOTA_EXHAUSTED, output_json=None,
                            output_sha256=None, quota_until_utc_ns=until)
                        receipt = native.runtime.receive(current.session, result)
                        assert receipt is not None and receipt is await future
                    state = native.runtime.book.state_record(P, current.account)
                    assert state is not None and state.until_utc_ns == until
                    assert state.cause is BrainReason.QUOTA_EXHAUSTED

                await quota(connected, 0, clock.now_utc_ns() + 3_600_000_000_000 if known else None)
                config = uvicorn.Config(app._framework(portal), host="127.0.0.1", port=port,
                    lifespan="off", log_level="error", proxy_headers=False,
                    ssl_certfile=str(tls.cert_file), ssl_keyfile=str(tls.key_file))
                config.load()
                server = uvicorn.Server(config)
                server.lifespan = config.lifespan_class(config)
                async with asyncio.timeout(WAIT):
                    await server.startup(sockets=[listener])
                assert server.started
                async with chromium(tmp_path, tls.ca_file) as browser:
                    target = await browser.call("Target.createTarget", {"url": "about:blank"})
                    attached = await browser.call("Target.attachToTarget", {
                        "targetId": target["targetId"], "flatten": True})
                    session = attached["sessionId"]
                    await browser.call("Runtime.enable", session=session)
                    await browser.call("DOM.enable", session=session)
                    await browser.call("Page.enable", session=session)
                    await browser.call("Emulation.setDeviceMetricsOverride", {
                        "width": 1280, "height": 1000, "deviceScaleFactor": 1, "mobile": False}, session=session)
                    await browser.call("Page.navigate", {"url": f"https://127.0.0.1:{port}/"}, session=session)
                    await browser.until("document.querySelector('#pair-code') && !document.querySelector('#pair-code').disabled", session)
                    assert await browser.observe("location.protocol === 'https:' && window.isSecureContext", session)
                    assert await browser.observe("document.querySelectorAll('input[type=password]').length === 0", session)
                    assert await browser.observe("document.querySelector('#claude-signin-code').type", session) == "text"
                    await browser.click('[data-provider="claude_cli"]', session)
                    await browser.until("!document.querySelector('#pair-code').disabled", session)
                    issued = value.custody.issue_pairing()
                    await browser.type("#pair-code", issued.code, session)
                    await browser.click("#pair-submit", session)
                    await browser.until("!document.querySelector('#claude-add').disabled", session)
                    expected_reset = ("\u0645\u0648\u0639\u062f \u0627\u0644\u062a\u062c\u062f\u062f \u0627\u0644\u0645\u0633\u062c\u0651\u0644:" if known else "\u0645\u0648\u0639\u062f \u062a\u062c\u062f\u062f \u0627\u0644\u062d\u0635\u0629 \u063a\u064a\u0631 \u0645\u0639\u0644\u0648\u0645")
                    await browser.until("document.querySelector('#account-list').textContent.includes(" + json.dumps(expected_reset) + ")", session)
                    assert await browser.observe('document.querySelector(\'#account-list\').textContent.includes("\\u0627\\u0644\\u0628\\u0631\\u064a\\u062f \\u0627\\u0644\\u0625\\u0644\\u0643\\u062a\\u0631\\u0648\\u0646\\u064a: \\u063a\\u064a\\u0631 \\u0645\\u0639\\u0631\\u0648\\u0641")', session)
                    assert await browser.observe('document.querySelector(\'#account-list\').textContent.includes("\\u0645\\u0635\\u062f\\u0631 \\u0627\\u0644\\u0634\\u0631\\u0648\\u0637:")', session)
                    assert await browser.observe('document.querySelector(\'#account-list\').textContent.includes("\\u062a\\u0627\\u0631\\u064a\\u062e \\u0645\\u0631\\u0627\\u062c\\u0639\\u0629 \\u0627\\u0644\\u0634\\u0631\\u0648\\u0637:")', session)

                    if not known:
                        return
                    # Select Pro using real key events; no form property assignment.
                    await browser.click("#claude-plan", session)
                    for key in ("Home", "ArrowDown", "ArrowDown", "Enter"):
                        for kind in ("keyDown", "keyUp"):
                            await browser.call("Input.dispatchKeyEvent", {"type": kind, "key": key, "windowsVirtualKeyCode": {"Home": 36, "ArrowDown": 40, "Enter": 13}[key]}, session=session)
                    assert await browser.observe("document.querySelector('#claude-plan').value", session) == "CLAUDE_PRO"
                    await browser.click("#claude-add", session)
                    await browser.until("document.querySelectorAll('#account-list .account-row').length === 1 && !document.querySelector('#claude-add').disabled", session)
                    # The freshly added account has a switch control; the actual active account differs.
                    await browser.click("#account-list .account-row .card-actions button:nth-child(2)", session)
                    await browser.until("document.querySelector('#claude-action-dialog').open", session)
                    assert await browser.observe("!document.querySelector('#claude-quota-warning').hidden && document.querySelector('#claude-quota-reset').textContent.includes('UTC')", session)
                    assert await browser.observe('document.querySelector(\'#claude-quota-terms\').textContent.includes("\\u0627\\u0644\\u0634\\u0631\\u0648\\u0637:")', session)
                    assert await browser.observe('document.querySelector(\'#claude-action-title\').textContent.includes("\\u062a\\u0641\\u0639\\u064a\\u0644 \\u0627\\u0644\\u062d\\u0633\\u0627\\u0628")', session)
                    await browser.click("#claude-action-close", session)
                    await browser.click("#account-list .account-row .card-actions button:first-child", session)
                    async with asyncio.timeout(WAIT):
                        start = await channel.sent.get()
                    assert start.verb is LinkVerb.SIGNIN_START and type(start.body) is SignInStart
                    signin = start.body
                    await browser.until("document.querySelector('#claude-signin-dialog').open", session)
                    native.runtime.signin_event(connected.session, accounts.event(signin.session_id, signin.account_id))
                    await browser.until("!document.querySelector('#claude-signin-link').hidden", session)
                    relay = native.client._signin_channel
                    assert relay is not None
                    assert await browser.observe("document.querySelector('#claude-signin-link').href", session) == accounts.ALLOWED_URL
                    assert await browser.observe("document.querySelector('#claude-signin-link').rel", session) == "noopener noreferrer"
                    # Anchor is inspected, never navigated: no provider request is issued.
                    await browser.click("#claude-signin-copy", session)
                    await browser.until('document.querySelector(\'#claude-signin-copy-status\').textContent === "\\u0646\\u064f\\u0633\\u062e \\u0631\\u0627\\u0628\\u0637 \\u0627\\u0644\\u062f\\u062e\\u0648\\u0644."', session)
                    unknown_expiry = "\u0645\u0648\u0639\u062f \u0627\u0646\u062a\u0647\u0627\u0621 \u0635\u0644\u0627\u062d\u064a\u0629 \u0627\u0644\u062f\u062e\u0648\u0644 \u063a\u064a\u0631 \u0645\u0639\u0644\u0648\u0645."
                    assert await browser.observe("document.querySelector('#claude-signin-expiry').textContent", session) == unknown_expiry
                    fresh_href = accounts.ALLOWED_URL + "&retry=2"
                    challenge_observer = await browser.watch_challenge(accounts.ALLOWED_URL, fresh_href, session)
                    await browser.type("#claude-signin-code", accounts.CODE, session)
                    await browser.click("#claude-signin-send", session)
                    async with asyncio.timeout(WAIT):
                        code = await channel.sent.get()
                    assert code.verb is LinkVerb.SIGNIN_CODE
                    assert native.runtime.signin_code_submissions(P, signin.account_id, signin.session_id) == 0
                    await browser.until('document.querySelector(\'#claude-signin-status\').textContent === "\\u0623\\u064f\\u0631\\u0633\\u0644 \\u0627\\u0644\\u0631\\u0645\\u0632. \\u0628\\u0627\\u0646\\u062a\\u0638\\u0627\\u0631 \\u0646\\u062a\\u064a\\u062c\\u0629 \\u0627\\u0644\\u062a\\u062d\\u0642\\u0642."', session)
                    old_delivered = asyncio.Event()
                    original_send = native.service._signin_send

                    async def observe_send(writer: asyncio.StreamWriter, peer: PeerSocket,
                        identity: PeerIdentity, reply: aw.AdminSignInEventV2 | aw.AdminRefusedV2) -> bool:
                        sent = await original_send(writer, peer, identity, reply)
                        if (sent and isinstance(reply, aw.AdminSignInEventV2)
                            and reply.session_id == signin.session_id and reply.code_submissions == 0
                            and reply.signin is not None and reply.signin.state is SignInState.WAITING_USER):
                            old_delivered.set()
                        return sent

                    with monkeypatch.context() as delivery:
                        delivery.setattr(native.service, "_signin_send", observe_send)
                        native.runtime.signin_event(connected.session, accounts.event(signin.session_id, signin.account_id))
                        async with asyncio.timeout(WAIT):
                            await old_delivered.wait()
                    assert await browser.observe("document.querySelector('#claude-signin-link').hidden && document.querySelector('#claude-signin-code-form').hidden && document.querySelector('#claude-signin-code').value === ''", session)
                    assert native.client._signin_channel is relay
                    # Same loop turn: browser can miss CODE_SUBMITTED and still sees the real runner epoch.
                    native.runtime.signin_event(connected.session, accounts.event(signin.session_id,
                        signin.account_id, state=SignInState.CODE_SUBMITTED, url=None, needs_paste=False))
                    native.runtime.signin_event(connected.session, accounts.event(signin.session_id,
                        signin.account_id, url=fresh_href, user_code="FRESH-CODE",
                        expires_utc_ns=clock.now_utc_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000))
                    assert await browser.challenge_observation(challenge_observer, session) == {
                        "cleared": True, "old_resurfaced": False, "fresh_visible": True}
                    assert await browser.observe("document.querySelector('#claude-signin-link').href", session) == fresh_href
                    assert await browser.observe("document.querySelector('#claude-signin-device').textContent", session) == "FRESH-CODE"
                    countdown = await browser.observe("""new Promise(resolve => {
                      const element = document.querySelector('#claude-signin-expiry');
                      const seconds = () => {
                        const found = element.textContent.match(/([0-9]+):([0-9]{2})/);
                        return found ? Number(found[1]) * 60 + Number(found[2]) : null;
                      };
                      const first = seconds();
                      const observer = new MutationObserver(() => {
                        const next = seconds();
                        if (first !== null && next !== null && next < first) {
                          observer.disconnect(); resolve({first, next});
                        }
                      });
                      observer.observe(element, {subtree:true, childList:true, characterData:true});
                    })""", session)
                    assert type(countdown) is dict
                    first_seconds, next_seconds = countdown["first"], countdown["next"]
                    assert type(first_seconds) is int and type(next_seconds) is int
                    assert 0 <= next_seconds < first_seconds <= FUNCTIONAL_JOURNAL_WAIT_MS // 1000
                    assert native.runtime.signin_code_submissions(P, signin.account_id, signin.session_id) == 1
                    assert native.client._signin_channel is relay
                    await browser.click("#claude-signin-cancel", session)
                    await browser.until('document.querySelector(\'#claude-signin-status\').textContent === "\\u0623\\u064f\\u0644\\u063a\\u064a\\u062a \\u062c\\u0644\\u0633\\u0629 \\u0627\\u0644\\u062f\\u062e\\u0648\\u0644."', session)
                    assert await browser.observe("document.querySelector('#claude-signin-link').hidden && document.querySelector('#claude-signin-code-form').hidden", session)
                    await browser.click("#claude-signin-close", session)
                    records = value.custody.records()
                    assert len(records) == 1
                    assert value.custody.revoke(records[0].token_digest)
                    await browser.click("#refresh", session)
                    await browser.until('document.querySelector(\'#account-list\').textContent.includes("\\u0644\\u0627 \\u062a\\u062a\\u0648\\u0641\\u0631 \\u062d\\u0633\\u0627\\u0628\\u0627\\u062a \\u0645\\u0642\\u0631\\u0648\\u0621\\u0629 \\u062d\\u0627\\u0644\\u064a\\u064b\\u0627.")', session)
                    assert await browser.observe("document.querySelector('#claude-signin-link').hidden && document.querySelector('#claude-signin-code').value === ''", session)
                    assert browser.exception_count == 0
            finally:
                primary = sys.exception()

                async def cleanup() -> None:
                    failures = []
                    if server is not None:
                        try:
                            async with asyncio.timeout(WAIT):
                                await server.shutdown(sockets=[listener])
                        except BaseException as error:
                            failures.append(error)
                    try:
                        listener.close()
                    except BaseException as error:
                        failures.append(error)
                    for owner in (portal, native.runtime):
                        try:
                            async with asyncio.timeout(WAIT):
                                await owner.close()
                        except BaseException as error:
                            failures.append(error)
                    if failures:
                        raise BaseExceptionGroup("portal browser fixture cleanup", failures)

                try:
                    await finish(asyncio.create_task(cleanup()))
                except BaseException as secondary:
                    if primary is not None and secondary is not primary:
                        raise primary from secondary
                    raise
