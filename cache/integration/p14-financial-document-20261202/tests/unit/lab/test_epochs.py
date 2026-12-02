"""BT6 epoch construction over SYNTHETIC bar summaries and listing facts (PLAN 4.7).

Every fixture is synthetic DATA shaped after the plan's named cases (SRMUSDT dead tail at a
flat 0.2870 with volume 0, OMGUSDT SETTLING with deliveryDate, a planted -90% delisted
symbol for LA-7); none is a captured archive row. No network, file or clock is used.
"""

import random
from collections.abc import Callable
from decimal import Decimal

import pytest

from trader.labdata import epochs as epochs_module
from trader.labdata.epochs import (
    BarSummary,
    EpochError,
    FolderBars,
    ListingFacts,
    build_epochs,
)
from trader.labdata.universe import UniverseIndex
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.exchange_models import SymbolStatus
from trader_domain.lab_vocab import LabLabel
from trader_domain.venues import InstrumentKey

D = Decimal
MIN = 60_000_000_000
T0 = 1_600_000_000_000_000_000
PERPETUAL_SENTINEL_NS = 4_133_404_800_000 * 1_000_000
"""The live-perpetual far-future deliveryDate (contract_family.ContractRecord), in ns."""


def _key(symbol: str) -> InstrumentKey:
    return InstrumentKey(ContractVenue.USD_M, symbol)


def _bar(index: int, volume: str, close: str) -> BarSummary:
    traded = D(volume) > 0
    return BarSummary(T0 + index * MIN, D(volume), 7 if traded else 0, D(close))


def _folder(symbol: str, bars: tuple[BarSummary, ...]) -> FolderBars:
    return FolderBars(
        key=_key(symbol),
        family=ContractFamily.CRYPTO_PERPETUAL,
        contract_multiplier=D(1),
        bar_interval_ns=MIN,
        bars=bars,
        source_ref=f"synthetic-folder-{symbol}",
        source_sha256="a" * 64,
    )


def _facts(
    symbol: str,
    status: SymbolStatus,
    *,
    observed: int,
    onboard: int | None = None,
    delivery: int | None = None,
) -> ListingFacts:
    return ListingFacts(
        key=_key(symbol),
        family=ContractFamily.CRYPTO_PERPETUAL,
        contract_multiplier=D(1),
        status=status,
        observed_ns=observed,
        onboard_ns=onboard,
        delivery_ns=delivery,
        source_ref=f"synthetic-exchangeinfo-{symbol}",
        source_sha256="b" * 64,
    )


def _srm() -> FolderBars:
    """Five traded bars, then a dead tail flat at 0.2870 with volume 0 (minutes 5..14)."""
    live = tuple(_bar(i, "120.5", str(D("0.30") - D(i) / 100)) for i in range(5))
    dead = tuple(_bar(i, "0", "0.2870") for i in range(5, 15))
    return _folder("SRMUSDT", live + dead)


def _omg() -> tuple[FolderBars, ListingFacts]:
    """Traded through minute 9; settlement (deliveryDate) at minute 6, seen at minute 20."""
    bars = tuple(_bar(i, "3", "1.25") for i in range(10))
    facts = _facts("OMGUSDT", SymbolStatus.SETTLING, observed=T0 + 20 * MIN, delivery=T0 + 6 * MIN)
    return _folder("OMGUSDT", bars), facts


def _planted() -> tuple[FolderBars, ListingFacts]:
    """A delisted symbol whose close falls 90% (1.00 -> 0.10) before its settlement."""
    closes = ("1.00", "0.80", "0.55", "0.30", "0.15", "0.10")
    bars = tuple(_bar(i, "9", close) for i, close in enumerate(closes))
    facts = _facts("PLNTUSDT", SymbolStatus.SETTLING, observed=T0 + 30 * MIN, delivery=T0 + 6 * MIN)
    return _folder("PLNTUSDT", bars), facts


def _new_listing() -> ListingFacts:
    """exchangeInfo only (no archive folder yet): TRADING with the far-future sentinel."""
    return _facts(
        "NEWUSDT",
        SymbolStatus.TRADING,
        observed=T0 + 40 * MIN,
        onboard=T0 + 35 * MIN,
        delivery=PERPETUAL_SENTINEL_NS,
    )


def _settled_pair() -> tuple[FolderBars, FolderBars]:
    """The old contract's ...SETTLED folder and the relisted live folder of the same base."""
    old = _folder("LUNAUSDT_SETTLED", tuple(_bar(i, "4", "2.0") for i in range(3)))
    live = _folder("LUNAUSDT", tuple(_bar(i, "4", "0.5") for i in range(2, 8)))
    return old, live


def _by_symbol(rows: tuple[InstrumentEpoch, ...]) -> dict[str, InstrumentEpoch]:
    return {x.key.symbol: x for x in rows}


def _index(rows: tuple[InstrumentEpoch, ...]) -> UniverseIndex:
    manifest = DataManifest(
        epochs=rows,
        files=(
            ManifestFile(
                name="synthetic-bars.bin",
                sha256="c" * 64,
                size_bytes=1,
                epoch_ids=tuple(x.epoch_id for x in rows),
                start_ns=T0,
                end_ns=T0 + 60 * MIN,
            ),
        ),
        universes=(),
        labels=(LabLabel.SURVIVORSHIP_RISK,),
    )
    return UniverseIndex(manifest)


def _tradable(rows: tuple[InstrumentEpoch, ...], symbol: str, at_ns: int) -> bool:
    return _index(rows).instrument_at(_key(symbol), at_ns).epoch is not None


# --- controls: each runs its subject on concrete input; each has a mutant below -----------------


def control_srm_dead_tail_is_never_tradable() -> None:
    rows = build_epochs((_srm(),), ())
    epoch = _by_symbol(rows)["SRMUSDT"]
    assert epoch.listed_from_ns == T0
    assert epoch.listed_to_ns == T0 + 5 * MIN  # close of the last traded bar (minute 4)
    assert _tradable(rows, "SRMUSDT", T0 + 5 * MIN - 1)
    for minute in range(5, 15):  # every dead bar, flat 0.2870 with volume 0
        assert not _tradable(rows, "SRMUSDT", T0 + minute * MIN)


def control_omg_settling_ends_at_delivery_date() -> None:
    folder, facts = _omg()
    rows = build_epochs((folder,), (facts,))
    epoch = _by_symbol(rows)["OMGUSDT"]
    assert (epoch.listed_from_ns, epoch.listed_to_ns) == (T0, T0 + 6 * MIN)
    assert _tradable(rows, "OMGUSDT", T0 + 6 * MIN - 1)
    for minute in range(6, 10):  # traded bars after the settlement are post-delist
        assert not _tradable(rows, "OMGUSDT", T0 + minute * MIN)


def control_planted_delisted_symbol_stays_selectable_while_listed() -> None:
    folder, facts = _planted()
    rows = build_epochs((folder, _srm()), (facts,))
    for minute in range(6):  # through the whole -90% path
        selected = _index(rows).universe_at(T0 + minute * MIN)
        assert "PLNTUSDT" in {x.key.symbol for x in selected.epochs}
    assert not _tradable(rows, "PLNTUSDT", T0 + 6 * MIN)


def control_future_delivery_date_is_not_an_end() -> None:
    rows = build_epochs((), (_new_listing(),))
    epoch = _by_symbol(rows)["NEWUSDT"]
    assert epoch.listed_from_ns == T0 + 35 * MIN
    assert epoch.listed_to_ns is None
    assert _tradable(rows, "NEWUSDT", T0 + 10_000 * MIN)
    assert not _tradable(rows, "NEWUSDT", T0 + 35 * MIN - 1)


def control_settled_folder_is_its_own_epoch() -> None:
    rows = build_epochs(_settled_pair(), ())
    by_symbol = _by_symbol(rows)
    assert set(by_symbol) == {"LUNAUSDT", "LUNAUSDT_SETTLED"}
    settled, live = by_symbol["LUNAUSDT_SETTLED"], by_symbol["LUNAUSDT"]
    assert (settled.listed_from_ns, settled.listed_to_ns) == (T0, T0 + 3 * MIN)
    assert (live.listed_from_ns, live.listed_to_ns) == (T0 + 2 * MIN, T0 + 8 * MIN)
    assert live.epoch_id != settled.epoch_id


def _all_inputs() -> tuple[tuple[FolderBars, ...], tuple[ListingFacts, ...]]:
    omg, omg_facts = _omg()
    planted, planted_facts = _planted()
    old, live = _settled_pair()
    return (_srm(), omg, planted, old, live), (omg_facts, planted_facts, _new_listing())


def control_output_is_independent_of_input_order() -> None:
    folders, facts = _all_inputs()
    expected = build_epochs(folders, facts)
    assert [x.epoch_id for x in expected] == sorted(x.epoch_id for x in expected)
    rng = random.Random(1207)  # noqa: S311 - a fixed test permutation, not a secret
    for _ in range(8):
        shuffled = [
            FolderBars(
                x.key,
                x.family,
                x.contract_multiplier,
                x.bar_interval_ns,
                tuple(rng.sample(x.bars, len(x.bars))),
                x.source_ref,
                x.source_sha256,
            )
            for x in folders
        ]
        rng.shuffle(shuffled)
        reordered = list(facts)
        rng.shuffle(reordered)
        actual = build_epochs(tuple(shuffled), tuple(reordered))
        assert actual == expected
        assert _index(actual).universe_at(T0 + 2 * MIN) == _index(expected).universe_at(
            T0 + 2 * MIN
        )


def test_srm_dead_tail_is_never_tradable() -> None:
    control_srm_dead_tail_is_never_tradable()


def test_omg_settling_ends_at_delivery_date() -> None:
    control_omg_settling_ends_at_delivery_date()


def test_planted_delisted_symbol_stays_selectable_while_listed_la7() -> None:
    control_planted_delisted_symbol_stays_selectable_while_listed()


def test_future_delivery_date_is_not_an_end() -> None:
    control_future_delivery_date_is_not_an_end()


def test_settled_folder_is_its_own_epoch() -> None:
    control_settled_folder_is_its_own_epoch()


def test_output_is_independent_of_input_order() -> None:
    control_output_is_independent_of_input_order()


def test_round_trip_through_universe_index_selects_exact_epochs() -> None:
    folders, facts = _all_inputs()
    rows = build_epochs(folders, facts)
    index = _index(rows)
    at_two = {x.key.symbol for x in index.universe_at(T0 + 2 * MIN).epochs}
    assert at_two == {"SRMUSDT", "OMGUSDT", "PLNTUSDT", "LUNAUSDT", "LUNAUSDT_SETTLED"}
    at_seven = {x.key.symbol for x in index.universe_at(T0 + 7 * MIN).epochs}
    assert at_seven == {"LUNAUSDT"}  # SRM dead tail, OMG post-delist and PLNT all closed
    at_fifty = {x.key.symbol for x in index.universe_at(T0 + 50 * MIN).epochs}
    assert at_fifty == {"NEWUSDT"}
    assert index.universe_at(T0).labels == (LabLabel.SURVIVORSHIP_RISK,)


def test_status_alone_neither_ends_nor_drops_an_epoch() -> None:
    folder, _ = _planted()
    ended = build_epochs(
        (folder,), (_facts("PLNTUSDT", SymbolStatus.CLOSE, observed=T0 + 30 * MIN),)
    )
    trading = build_epochs(
        (folder,), (_facts("PLNTUSDT", SymbolStatus.TRADING, observed=T0 + 30 * MIN),)
    )
    assert [(x.listed_from_ns, x.listed_to_ns) for x in ended] == [(T0, T0 + 6 * MIN)]
    assert [(x.listed_from_ns, x.listed_to_ns) for x in trading] == [(T0, T0 + 6 * MIN)]


def test_dead_only_folder_yields_no_epoch_and_dead_gap_inside_stays() -> None:
    dead = _folder("DEADUSDT", tuple(_bar(i, "0", "0.2870") for i in range(4)))
    assert build_epochs((dead,), ()) == ()
    gap = _folder(
        "GAPUSDT", (_bar(0, "1", "1"), _bar(1, "0", "1"), _bar(2, "0", "1"), _bar(3, "2", "1"))
    )
    (epoch,) = build_epochs((gap,), ())
    assert (epoch.listed_from_ns, epoch.listed_to_ns) == (T0, T0 + 4 * MIN)


def test_combined_source_digest_binds_both_inputs() -> None:
    folder, facts = _omg()
    (epoch,) = build_epochs((folder,), (facts,))
    assert epoch.source_ref == folder.source_ref
    assert epoch.source_sha256 not in (folder.source_sha256, facts.source_sha256)
    other = ListingFacts(
        facts.key,
        facts.family,
        facts.contract_multiplier,
        facts.status,
        facts.observed_ns,
        facts.onboard_ns,
        facts.delivery_ns,
        facts.source_ref,
        "d" * 64,
    )
    (changed,) = build_epochs((folder,), (other,))
    assert changed.source_sha256 != epoch.source_sha256


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda: BarSummary(T0, D(0), 3, D(1)), id="zero-volume-with-trades"),
        pytest.param(lambda: BarSummary(T0, D(-1), 0, D(1)), id="negative-volume"),
        pytest.param(
            lambda: _facts("OMGUSDT", SymbolStatus.SETTLING, observed=T0), id="settling-no-date"
        ),
        pytest.param(
            lambda: _facts("OMGUSDT", SymbolStatus.TRADING, observed=T0, onboard=T0 + 1),
            id="onboard-after-snapshot",
        ),
        pytest.param(
            lambda: _folder("OMGUSDT", (_bar(0, "1", "1"), _bar(0, "2", "1"))),
            id="duplicate-open-time",
        ),
        pytest.param(lambda: build_epochs((_srm(), _srm()), ()), id="duplicate-folder"),
        pytest.param(
            lambda: build_epochs(
                (_omg()[0],),
                (_facts("OMGUSDT", SymbolStatus.SETTLING, observed=T0 + 9 * MIN, delivery=T0),),
            ),
            id="delivery-before-first-trade",
        ),
        pytest.param(
            lambda: build_epochs(
                (_omg()[0],),
                (
                    ListingFacts(
                        _key("OMGUSDT"),
                        ContractFamily.QUARTERLY_DELIVERY,
                        D(1),
                        SymbolStatus.TRADING,
                        T0,
                        None,
                        None,
                        "x",
                        "b" * 64,
                    ),
                ),
            ),
            id="family-disagreement",
        ),
        pytest.param(lambda: build_epochs([_srm()], ()), id="list-not-tuple"),  # type: ignore[arg-type]
    ],
)
def test_inconsistent_inputs_are_refused(build: Callable[[], object]) -> None:
    with pytest.raises(EpochError):
        build()


# --- mutants: each replaces one guard of the subject and must turn its control RED --------------


def test_mutant_m12_10_dropping_delisted_turns_the_la7_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_planted_delisted_symbol_stays_selectable_while_listed()
    original = epochs_module._epoch_of

    def drop_delisted(
        key: InstrumentKey, folder: FolderBars | None, facts: ListingFacts | None
    ) -> InstrumentEpoch | None:
        if facts is not None and facts.status is not SymbolStatus.TRADING:
            return None
        return original(key, folder, facts)

    monkeypatch.setattr(epochs_module, "_epoch_of", drop_delisted)
    with pytest.raises(AssertionError):
        control_planted_delisted_symbol_stays_selectable_while_listed()


def test_mutant_m12_11_post_delist_bars_tradable_turns_the_omg_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_omg_settling_ends_at_delivery_date()
    monkeypatch.setattr(epochs_module, "_clip", lambda end, _delivery: end)
    with pytest.raises(AssertionError):
        control_omg_settling_ends_at_delivery_date()


def test_mutant_dead_bars_counted_as_traded_turns_the_srm_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_srm_dead_tail_is_never_tradable()
    monkeypatch.setattr(epochs_module, "_traded", lambda _bar: True)
    with pytest.raises(AssertionError):
        control_srm_dead_tail_is_never_tradable()


def test_mutant_epoch_end_from_a_future_date_turns_its_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_future_delivery_date_is_not_an_end()

    def any_delivery(facts: ListingFacts | None) -> int | None:
        return None if facts is None else facts.delivery_ns

    monkeypatch.setattr(epochs_module, "_known_delivery", any_delivery)
    with pytest.raises(AssertionError):
        control_future_delivery_date_is_not_an_end()


def test_mutant_settled_merged_into_live_turns_its_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_settled_folder_is_its_own_epoch()

    def merge_settled(key: InstrumentKey) -> InstrumentKey:
        return InstrumentKey(key.segment, key.symbol.removesuffix("_SETTLED"))

    def merging_build(
        folders: tuple[FolderBars, ...], facts: tuple[ListingFacts, ...]
    ) -> tuple[InstrumentEpoch, ...]:
        groups: dict[InstrumentKey, list[FolderBars]] = {}
        for folder in folders:
            groups.setdefault(merge_settled(folder.key), []).append(folder)
        merged = tuple(
            FolderBars(
                key,
                group[0].family,
                group[0].contract_multiplier,
                group[0].bar_interval_ns,
                tuple({bar.open_time_ns: bar for f in group for bar in f.bars}.values()),
                group[0].source_ref,
                group[0].source_sha256,
            )
            for key, group in groups.items()
        )
        return original_build(merged, facts)

    original_build = epochs_module.build_epochs
    monkeypatch.setitem(globals(), "build_epochs", merging_build)
    with pytest.raises(AssertionError):
        control_settled_folder_is_its_own_epoch()
    # The narrower key-only mutant meets the duplicate-key guard (lesson 46): also RED.
    monkeypatch.setitem(globals(), "build_epochs", original_build)
    monkeypatch.setattr(epochs_module, "_instrument", merge_settled)
    with pytest.raises(EpochError):
        control_settled_folder_is_its_own_epoch()


def test_mutant_keeping_input_order_turns_the_determinism_control_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    control_output_is_independent_of_input_order()
    original = epochs_module.build_epochs

    def unsorted_build(
        folders: tuple[FolderBars, ...], facts: tuple[ListingFacts, ...]
    ) -> tuple[InstrumentEpoch, ...]:
        rows = {x.key: x for x in original(folders, facts)}
        # Emit in the caller's folder order, then the facts-only rows: input order leaks out.
        keys = [x.key for x in folders] + [x.key for x in facts]
        return tuple(rows.pop(key) for key in keys if key in rows)

    monkeypatch.setitem(globals(), "build_epochs", unsorted_build)
    with pytest.raises(AssertionError):
        control_output_is_independent_of_input_order()
