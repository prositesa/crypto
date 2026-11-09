"""Original N1 first-evaluation key ordinals only; never performance acceptance."""

from __future__ import annotations

import json
import sys
from contextlib import contextmanager
from hashlib import sha256
from types import CodeType, FunctionType
from typing import TYPE_CHECKING

import pytest

from tests.unit.service import test_native_system_history_real_clock as original
from trader.risk import replay_scope as scope
from trader_domain.risk_replay import _decode_replayed_context as full_decode

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

    type Fingerprint = tuple[bytes, str, str, bytes]


def _fingerprint(values: Mapping[str, object]) -> Fingerprint | None:
    data = values.get("data")
    context = values.get("expected_context_hash")
    release = values.get("expected_release_sha256")
    record = values.get("expected_record_bytes")
    if (
        type(data) is not bytes
        or type(context) is not str
        or type(release) is not str
        or type(record) is not bytes
    ):
        return None
    return sha256(data).digest(), context, release, sha256(record).digest()


def _nested_codes(code: CodeType) -> Iterator[CodeType]:
    yield code
    for value in code.co_consts:
        if type(value) is CodeType:
            yield from _nested_codes(value)


@contextmanager
def _observe_keys(window: CodeType) -> Iterator[None]:  # noqa: C901, PLR0915 -- Keep fixed-code observations, bounded output and unconditional tool retirement together.
    """Read primitive argument fingerprints transiently; retain/log only ordinals."""
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    scoped = scope._decode_replayed_context.__code__
    full = full_decode.__code__
    labels = {scoped: "SCOPED_REQUEST", full: "FULL_VALIDATION"}
    events: list[dict[str, object]] = []
    keys: dict[Fingerprint, int] = {}
    armed = False
    windows = 0
    finished = False
    unknown = False

    def ordinal(key: Fingerprint | None) -> int | None:
        nonlocal unknown
        if key is None:
            unknown = True
            return None
        if key not in keys:
            if len(keys) >= 32:
                unknown = True
                return None
            keys[key] = len(keys)
        return keys[key]

    def started(code: CodeType, _offset: int) -> None:
        nonlocal armed, windows, unknown
        if code is window:
            windows += 1
            armed = windows == 1
            unknown = unknown or windows != 1
            return
        if not armed:
            return
        frame = sys._getframe(1)
        if frame.f_code is not code or len(events) >= 128:
            unknown = True
            return
        key = ordinal(_fingerprint(frame.f_locals))
        held = scope._CURRENT.get()
        prior = None
        if held is not None and held.entry is not None:
            data, context, release, record = held.entry[0]
            prior = ordinal(
                _fingerprint(
                    {
                        "data": data,
                        "expected_context_hash": context,
                        "expected_release_sha256": release,
                        "expected_record_bytes": record,
                    }
                )
            )
        events.append(
            {
                "kind": labels[code],
                "key": key,
                "active_frame": held is not None and held.active,
                "entry_key": prior,
            }
        )

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        nonlocal armed, finished
        if code is window and armed:
            armed = False
            finished = True

    monitor.use_tool_id(tool, "original-first-evaluate-key-ordinals")
    try:
        assert monitor.get_events(tool) == 0
        monitor.register_callback(tool, monitor.events.PY_START, started)
        monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
        for code in labels:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        monitor.set_local_events(tool, window, monitor.events.PY_START | monitor.events.PY_RETURN)
        yield
    finally:
        for code in (*labels, window):
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(i) for i in range(6)) == before
        print(  # noqa: T201 -- Fixed tags/ordinals only; no payload, hashes, args, locals or callers.
            "ORIGINAL_FIRST_EVAL_KEY_TRACE "
            + json.dumps(
                {
                    "grade": "UNKNOWN" if unknown or not finished else "BOUNDED_DIAGNOSTIC",
                    "windows": windows,
                    "finished": finished,
                    "key_count": len(keys),
                    "event_limit": 128,
                    "key_limit": 32,
                    "events": events,
                    "limits": "entry equality is not ownership or acceptance; overhead unqualified",
                },
                sort_keys=True,
            )
        )
        keys.clear()


def test_original_first_evaluation_decoder_key_ordinals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    candidates = {
        nested
        for value in vars(original).values()
        if type(value) is FunctionType
        for nested in _nested_codes(value.__code__)
        if nested.co_name == "profile_first_evaluation"
    }
    assert len(candidates) == 1
    with _observe_keys(candidates.pop()):
        original.test_actual_system_clock_source_adopts_prior_and_current_system_fills_once(
            tmp_path, monkeypatch, capsys
        )
    pytest.fail("DIAGNOSTIC_ONLY: original case completed; no current performance acceptance")
