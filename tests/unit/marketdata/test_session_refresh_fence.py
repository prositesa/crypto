"""A later push of the SAME session refreshes its row; only a different session closes.

The tradingSession stream repeats the current session with a new event time ``E``. That
reception metadata must not close the SESSION scope (a restriction); a different session
type or bound still closes it, and its own completion repairs it.
"""

from dataclasses import replace

from tests.unit.ctl.market_source_support import native_world
from tests.unit.marketdata.support import receipt_at
from trader.risk.market_source import _compact_fences, _FencePoint
from trader_domain.contract_family import SessionGroup
from trader_domain.market_models import SessionState, SessionType
from trader_domain.market_ports import SessionEvent
from trader_domain.market_source import _SourceFamily


def test_a_later_push_of_the_same_session_never_closes_the_session_scope() -> None:
    world = native_world()
    world.load()
    now = world.clock.now_utc_ns() // 1_000_000
    state = SessionState(
        group=SessionGroup.EQUITY,
        session_type=SessionType.NO_TRADING,
        start_ms=now - 1,
        end_ms=now + 60_000,
        event_ms=now,
    )
    key = (_SourceFamily.SESSION, (SessionGroup.EQUITY.value,))

    def apply(value: SessionState) -> _FencePoint | None:
        world.hub._store.apply_session(
            SessionEvent(stream="!tradingSession", state=value), receipt_at(world.clock)
        )
        owned = world.bundle.repository._capture_root().market
        assert owned is not None
        return _compact_fences(owned.fences).states.get(key)

    first = apply(state)
    assert first is not None
    # A repeated push with only a new reception time: no closure, same fence point.
    assert apply(replace(state, event_ms=now + 1_000)) == first
    assert apply(replace(state, event_ms=None)) == first
    # A different session is a restriction: closed, then repaired by its completion.
    changed = apply(replace(state, session_type=SessionType.REGULAR, event_ms=now + 2_000))
    assert changed is not None
    assert changed != first
    assert changed.closed is False
    assert changed.sequence > first.sequence
    moved = apply(replace(state, session_type=SessionType.REGULAR, end_ms=now + 120_000))
    assert moved is not None
    assert moved != changed
    assert moved.closed is False


def test_session_refresh_fence_pins_its_subject_constants() -> None:
    assert SessionGroup.EQUITY.value == "EQUITY"
    assert _SourceFamily.SESSION.value == "SESSION"
