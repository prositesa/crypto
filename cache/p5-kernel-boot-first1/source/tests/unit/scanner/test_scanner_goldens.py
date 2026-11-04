"""Scanner goldens (task OP7; laws L7 and L10): the product's decisions on FX-3 (SYNTHETIC pump
shapes and the BTC shock), FX-4 (CAPTURED crash days) and FX-6 (CAPTURED P4 1h klines) equal the
expected files in data/, which the independent references of oracles/ wrote (never product
output); each file's decision hash is pinned; and the files equal the references again (the cheap
ones whole, the slow ones on one day or one symbol). During every replay the host clock raises.

What the goldens pin, in plain words:
  * FX-3: STEP, RAMP and STEP_IN_WARMUP alarm once the volume confirms (VR_60 >= 5) and are
    recorded at the move's first push; SPIKE_REVERT_2S and THIN_BOOK_PUMP are recorded (the catch-
    rate denominator) but never alarm (no volume); BTC_SHOCK latches SHOCK_DOWN 11.7 s into a
    -250 bps minute.
  * FX-4: the alarms and records of every symbol on the three crash days; the BtcState sequence
    of each day; STRESS enters on 2020-03-12 (11:15 UTC), 2021-05-19 (13:15) and 2025-10-10 (21:30)
    from the BTCUSDT 15m moves.
  * FX-6: the regime v1 transitions of five symbols over 20 days of hourly bars.
"""

from typing import Final

import pytest

from tests.unit.scanner.oracles import goldens
from tests.unit.scanner.runs import PRODUCT_RUNS
from trader_domain import clock

PINNED_HASHES: Final = {
    "btc_fx3_expected.json": "ddb6aae8bf8b1da0a4ab3aa169cb368378c964a99f8a450b1fb7c3845e42e71a",
    "btc_fx4_expected.json": "91685000df0d99e2b1dbb4ccf13aeaeaccfb2c37b2f7248e1b7ad5f5ff946653",
    "regime_fx4_expected.json": "a39cee92bdbd9d030dbc58c9d6534b7356ad6582c7df9caa5c72b883c7c19e52",
    "regime_fx6_expected.json": "805051c472d670cf84adefaa218ef659d9063369cf2abba0fa8d839e4b5dbc85",
    "surge_fx3_expected.json": "1e38afb73a8d0651f68476280540d757aad3ab4e6cf8bbdec1d252b5b54a8f93",
    "surge_fx4_expected.json": "e0fa8364085f77b1964dca78cf4184339c7abf04f1dbbe0dba229f65d4b31231",
}
"""The decision hash of each expected file (law L7: the same in leg A, leg B and arm64)."""


@pytest.fixture(autouse=True)
def _host_clock_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> int:
        raise AssertionError("a golden replay read the host clock")

    for name in ("now_utc_ns", "now_utc", "monotonic_ns", "read_bracket"):
        monkeypatch.setattr(clock.SystemClock, name, refuse)


@pytest.mark.parametrize("name", sorted(PRODUCT_RUNS))
def test_the_product_reproduces_the_expected_decisions(name: str) -> None:
    expected = goldens.load_expected(name)
    got = PRODUCT_RUNS[name]()
    assert got == expected["decisions"]
    assert goldens.decision_hash(got) == expected["decision_hash"]
    assert expected["decision_hash"] == PINNED_HASHES[name]


@pytest.mark.parametrize(
    "name", ["surge_fx3_expected.json", "btc_fx3_expected.json", "regime_fx4_expected.json"]
)
def test_the_cheap_expected_files_are_the_references_output(name: str) -> None:
    assert goldens.expected_document(name) == goldens.load_expected(name)


def test_one_crash_day_of_surges_and_btc_states_is_the_references_output() -> None:
    surges: dict[str, object] = goldens.load_expected("surge_fx4_expected.json")["decisions"]  # type: ignore[assignment]
    states: dict[str, object] = goldens.load_expected("btc_fx4_expected.json")["decisions"]  # type: ignore[assignment]
    assert goldens.surge_fx4(("2025-10-10",))["2025-10-10"] == surges["2025-10-10"]
    assert goldens.btc_fx4(("2025-10-10",))["2025-10-10"] == states["2025-10-10"]


def test_one_symbol_of_regime_transitions_is_the_references_output() -> None:
    regimes: dict[str, object] = goldens.load_expected("regime_fx6_expected.json")["decisions"]  # type: ignore[assignment]
    assert goldens.regime_fx6(("BTCUSDT",))["BTCUSDT"] == regimes["BTCUSDT"]


def test_the_goldens_say_what_the_docstring_says() -> None:
    fx3: dict[str, dict[str, list[list[object]]]] = goldens.load_expected(
        "surge_fx3_expected.json"
    )["decisions"]  # type: ignore[assignment]
    for shape in ("STEP", "RAMP", "STEP_IN_WARMUP"):
        assert fx3[shape]["alarms"]
        assert fx3[shape]["records"]
    for shape in ("SPIKE_REVERT_2S", "THIN_BOOK_PUMP"):
        assert not fx3[shape]["alarms"]
        assert fx3[shape]["records"]
    shock: list[list[object]] = goldens.load_expected("btc_fx3_expected.json")["decisions"]  # type: ignore[assignment]
    assert shock[-1] == [11_681, "SHOCK_DOWN"]
    stress: dict[str, dict[str, list[list[object]]]] = goldens.load_expected(
        "regime_fx4_expected.json"
    )["decisions"]  # type: ignore[assignment]
    entries = {
        day: [row[0] for row in value["transitions"] if row[1:] == ["ENTER", "STRESS"]]
        for day, value in stress.items()
    }
    assert entries == {
        "2020-03-12": [1_584_011_700_000],
        "2021-05-19": [1_621_430_100_000],
        "2025-10-10": [1_760_131_800_000],
    }
