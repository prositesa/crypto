"""Pure immutable history boundaries; values alone are never producer authority."""

from typing import Any

import pytest

from trader_domain.market_quality import InputKind
from trader_domain.quality_publication import (
    _copy_native_history,
    _NativeQualityHistory,
    _NativeTrack,
)


def test_native_history_is_detached_without_default_reseeding() -> None:
    track = _NativeTrack(None, 123, 120, None, None, long_clear=False, transitions=2)
    source = _NativeQualityHistory(
        (("BTCUSDT", InputKind.CONNECTION, track),),
        (("BTCUSDT", InputKind.CONNECTION),),
        3,
        4,
        100,
        ("BTCUSDT",),
    )
    result = _copy_native_history(source)
    assert result == source
    assert result is not source
    assert result.tracks[0][2] is not track
    object.__setattr__(track, "pending_since_ns", 0)
    assert result.tracks[0][2].pending_since_ns == 120
    assert result.resume_epoch == 4
    assert result.resume_since_ns == 100
    with pytest.raises(TypeError):
        _copy_native_history(None)


def test_history_refuses_a_repeated_track_instead_of_collapsing_it() -> None:
    track = _NativeTrack(None, 1, None, None, None, long_clear=False, transitions=0)
    duplicate = ("BTCUSDT", InputKind.CONNECTION, track)
    source = _NativeQualityHistory((duplicate, duplicate))
    with pytest.raises(ValueError, match="repeats"):
        _copy_native_history(source)


class _SeenDonor:
    def __init__(self) -> None:
        self.called = False

    def __iter__(self) -> Any:
        self.called = True
        raise AssertionError("seen pair was unpacked before native shape check")


def test_seen_history_checks_native_pair_before_unpacking() -> None:
    donor = _SeenDonor()
    source = _NativeQualityHistory()
    object.__setattr__(source, "seen", (donor,))
    with pytest.raises(ValueError, match="seen shape"):
        _copy_native_history(source)
    assert not donor.called


@pytest.mark.parametrize("field", ["backward_steps", "resume_epoch", "resume_since_ns"])
def test_history_rejects_boolean_counters_and_times(field: str) -> None:
    source = _NativeQualityHistory()
    object.__setattr__(source, field, True)
    with pytest.raises(TypeError):
        _copy_native_history(source)


def test_each_track_in_a_copied_history_keeps_pending_and_clearing_originals() -> None:
    track = _NativeTrack(None, 30, 10, 20, None, long_clear=True, transitions=4)
    source = _NativeQualityHistory((("BTCUSDT", InputKind.MARK, track),))
    result = _copy_native_history(source)
    assert result.tracks[0][2] is not track
    assert result.tracks[0][2].last_ns == 30
    assert result.tracks[0][2].pending_since_ns == 10
    assert result.tracks[0][2].clearing_since_ns == 20
    assert result.tracks[0][2].long_clear is True
    assert result.tracks[0][2].transitions == 4
