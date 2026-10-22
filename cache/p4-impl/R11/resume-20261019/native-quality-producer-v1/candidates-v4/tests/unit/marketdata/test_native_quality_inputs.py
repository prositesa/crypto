"""Pure immutable history boundaries; values alone are never producer authority."""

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
