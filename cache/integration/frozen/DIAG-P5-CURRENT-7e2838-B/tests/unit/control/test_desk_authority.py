"""E17 ControlDesk.authority: a read-only identity read of the desk's own AuthorityState.

Composition compares it by identity with the AuthorityState live.status reads (Root/UID decision
F6). Reading it voids nothing, writes no row and calls no port; there is no setter.
"""

import asyncio

import pytest

from tests.unit.control.support import FakeAccount, RecordingAudit, RecordingFallback, authority
from tests.unit.control.test_actions import DEADLINE, EntryGate, SafeBox, _desk, _live
from trader.sys.control.actions import ControlDesk


def test_the_desk_exposes_its_own_authority_for_identity_only() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    state = _live(audit, fallback)
    other = authority()
    account, gate, box = FakeAccount(), EntryGate(), SafeBox()
    desk = _desk(state, account, gate, box)
    rows = list(audit.rows)
    assert desk.authority is state
    assert desk.authority is not other
    # The read changes nothing: LIVE stays authorized, no row, no port call.
    assert state.live_authorized is True
    assert audit.rows == rows
    assert (gate.books, box.halts, account.calls) == ([], [], [])
    with pytest.raises(AttributeError):
        desk.authority = other  # type: ignore[misc]
    assert desk.authority is state
    declared = ControlDesk.__dict__["authority"]
    assert type(declared) is property
    assert declared.fset is None
    assert declared.fdel is None


def test_the_authority_read_is_the_state_the_desk_voids() -> None:
    audit, fallback = RecordingAudit(), RecordingFallback()
    state = _live(audit, fallback)
    desk = _desk(state, FakeAccount(), EntryGate(), SafeBox())
    asyncio.run(desk.stop_live(actor="HUMAN", deadline_ns=DEADLINE))
    assert desk.authority is state
    assert desk.authority.live_authorized is False
    assert desk.authority.stop_live_active is True
