"""The default market runtime exposes its existing native source owner."""

from pathlib import Path

import pytest

from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_default_paper_full_path as paper_cases
from tests.unit.service import test_native_paper_inputs as input_cases
from trader.sys.service.paper_service import _market_source
from trader_domain.clock import SystemClock


def test_default_market_runtime_returns_same_original_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same real source and hub; identity itself does not imply readiness."""

    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            assert isinstance(rig.clock, SystemClock)
            peer.serve_rest(rig)
            async with input_cases._offloop_actual_core(tmp_path, rig.clock) as (
                settings,
                store,
                _writer,
            ):
                initial = (rig, streams, settings, store)
                async with paper_cases._default_runtime(initial, monkeypatch) as (owner, public):
                    source = owner._paper_public_source
                    assert source is not None
                    assert public.native_source is source
                    assert _market_source(public) is source
                    assert source._hub is public.hub
                    assert source._bundle is owner._paper_public_bundle

    run_async(scenario())
