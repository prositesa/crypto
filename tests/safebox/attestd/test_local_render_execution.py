"""Actual existing profile exclusions; no synthetic Ollama profile or native grant."""

import asyncio
from dataclasses import replace

import pytest

from tests.safebox.attestd.test_local_render_protocol import reply, request
from tests.safebox.attestd.test_slots import profiles
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.attestd.execution import HelperExecution
from trader_safebox.attestd.helper_client import HelperClient, HelperHeldError
from trader_safebox.attestd.local_render_protocol import LocalRenderContext, LocalRenderRequestV1
from trader_safebox.attestd.protocol import BoundCall, ProtocolError, bind_call, decode_request
from trader_safebox.attestd.spawn_profile import ProfileError
from trader_safebox.vault.clock import SystemClock


def test_current_profile_table_keeps_ollama_uid_unlisted() -> None:
    table = profiles()
    with pytest.raises(ProfileError, match="unknown runner peer"):
        table.listed_peer(1139)
    with pytest.raises(ProfileError, match="unknown runner peer"):
        table.for_peer(1139)


def test_local_discriminator_is_closed_before_legacy_parser_fallback() -> None:
    with pytest.raises(ProtocolError, match="invalid local render request"):
        decode_request(b'{"type":"local.render","version":"1","ready":true}')


def test_foreign_profile_stops_before_context_charter_or_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Context:
        calls = 0

        async def for_local_render(
            self, _call: BoundCall, _request: LocalRenderRequestV1
        ) -> LocalRenderContext:
            self.calls += 1
            return reply().context

    class Charter:
        calls = 0

        async def charter_core(self) -> bytes:
            self.calls += 1
            return b"unit charter"

    async def run() -> None:
        table, clock = profiles(), SystemClock()
        original = request()
        foreign = replace(original, call=replace(original.call, model="gpt-test"))
        call = bind_call(foreign.call, peer_uid=1133, profiles=table)
        helper = HelperClient(
            clock,
            frame_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            cleanup_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        context, charter = Context(), Charter()
        owner = HelperExecution(table, helper, clock, charter=charter, local_context=context)

        async def spawn(*_args: object, **_kwargs: object) -> None:
            pytest.fail("LOCAL_RENDER must not spawn a helper")

        monkeypatch.setattr(helper, "start_call", spawn)
        with pytest.raises(HelperHeldError, match="CHARTER_BINDING_REFUSED"):
            await owner.render_local(call, foreign)
        assert context.calls == charter.calls == 0

    asyncio.run(run())
