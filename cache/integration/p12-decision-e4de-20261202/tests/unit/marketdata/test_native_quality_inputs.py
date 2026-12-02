"""Pure immutable history boundaries; values alone are never producer authority.

The history is frozen and checks its keys once, when it is built (validate once, OQ1);
the hop returns the same value.
"""

import pytest

from trader_domain.market_quality import InputKind
from trader_domain.quality_publication import (
    _copy_native_history,
    _NativeQualityHistory,
    _NativeTrack,
)


def test_native_history_hop_returns_the_same_value_without_default_reseeding() -> None:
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
    assert result is source
    assert result.tracks[0][2].pending_since_ns == 120
    assert result.resume_epoch == 4
    assert result.resume_since_ns == 100
    with pytest.raises(TypeError):
        _copy_native_history(None)


def test_history_refuses_a_repeated_track_instead_of_collapsing_it() -> None:
    track = _NativeTrack(None, 1, None, None, None, long_clear=False, transitions=0)
    duplicate = ("BTCUSDT", InputKind.CONNECTION, track)
    with pytest.raises(ValueError, match="repeats"):
        _NativeQualityHistory((duplicate, duplicate))


def test_history_refuses_a_repeated_seen_pair_instead_of_collapsing_it() -> None:
    pair = ("BTCUSDT", InputKind.CONNECTION)
    with pytest.raises(ValueError, match="repeats"):
        _NativeQualityHistory(seen=(pair, pair))


def test_each_track_in_a_history_keeps_pending_and_clearing_originals() -> None:
    track = _NativeTrack(None, 30, 10, 20, None, long_clear=True, transitions=4)
    source = _NativeQualityHistory((("BTCUSDT", InputKind.MARK, track),))
    result = _copy_native_history(source)
    assert result.tracks[0][2].last_ns == 30
    assert result.tracks[0][2].pending_since_ns == 10
    assert result.tracks[0][2].clearing_since_ns == 20
    assert result.tracks[0][2].long_clear is True
    assert result.tracks[0][2].transitions == 4


def test_native_quality_inputs_pins_its_subject_constants() -> None:
    assert InputKind.CONNECTION.value == "CONNECTION"
