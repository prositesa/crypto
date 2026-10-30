"""The keys of the market data hub (Phase 3, tasks T10 and T11): documents, class, bounds, settings.

The defaults themselves are pinned in ``test_defaults.py``. Here: the name is written in the two
documents that own it, the key is class H with AI reach NEVER, the range is enforced when the
settings load (the refresh from 60 to 3600 seconds, the rotation from 1 to 24 hours, the speeds from
their enums), and the hub settings are built from the loaded values without a default of their own.
The cross-key rules of the stream timings are tested here too, and so are the ``book.*`` keys of
task T12 (an enum of numbers, a comma separated text and three rules between keys), at the end.
"""

from collections.abc import Sequence
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import row, valid_bootstrap
from trader.config import ConfigError, ConfigRow, IssueKind, build_settings, default_registry
from trader.config import keys as k
from trader.config.consistency import check_consistency
from trader.config.registry import AnyKey
from trader.config.vocab import AiReach, BookSnapshotLimit, KeyClass
from trader.marketdata.settings import SETTINGS_KEYS, MarketSettings
from trader_domain.market_models import StreamHost

DOCS: Final = PROJECT_ROOT / "docs"
NAMES: Final = [key.name for key in k.PHASE_3_HUB_KEYS]
REFRESH: Final = "data.exchange_info.refresh_s"
STREAM_NAMES: Final = [
    "stream.coinm_host",
    "stream.markprice_speed_s",
    "stream.depth_speed_ms",
    "stream.compression",
    "stream.rotate_after_h",
    "stream.reconnect.backoff_initial_ms",
    "stream.reconnect.backoff_max_ms",
    "stream.reconnect.max_per_h",
    "stream.silence_abort_s",
]
BOOK_NAMES: Final = [
    "book.snapshot_limit",
    "book.max_symbols",
    "book.max_resyncs_per_hour",
    "book.resync_cooloff_s",
    "book.align_deadline_s",
    "book.verify_max_age_s",
    "book.min_levels",
    "book.watch_symbols",
]
TASK_OF: Final = {
    REFRESH: "task T10",
    **dict.fromkeys(STREAM_NAMES, "task T11"),
    **dict.fromkeys(BOOK_NAMES, "task T12"),
}


def refused(rows: Sequence[ConfigRow]) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), rows)
    return caught.value


def test_the_hub_keys_are_registered_once_and_apart_from_the_quality_keys() -> None:
    assert [REFRESH, *STREAM_NAMES, *BOOK_NAMES] == NAMES
    registered = [key.name for key in k.REGISTERED_KEYS]
    for name in NAMES:
        assert registered.count(name) == 1
    assert not set(NAMES) & {key.name for key in k.PHASE_3_KEYS}
    assert not set(NAMES) & {key.name for key in k.PHASE_2_KEYS}
    assert not set(NAMES) & {key.name for key in k.STEP_1B_KEYS}


@pytest.mark.parametrize("name", NAMES)
def test_every_hub_key_is_class_h_and_never_reachable_by_an_ai(name: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    rule = registry.rule_for(name)
    assert key.cls is KeyClass.H
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    assert rule.prefix == name.split(".", maxsplit=1)[0] + "."
    assert "PROPOSED" not in key.source
    assert key.source.strip()
    assert not key.secret_reference


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("document", ["GLOSSARY.md", "MARKET_INTELLIGENCE.md"])
def test_every_hub_key_is_named_in_the_documents_that_own_it(name: str, document: str) -> None:
    text = (DOCS / document).read_text(encoding="utf-8")
    assert f"`{name}`" in text, f"{name} is not in {document}"
    assert f"Phase 3, {TASK_OF[name]}" in text


def test_the_rename_and_the_new_default_are_written_down() -> None:
    glossary = (DOCS / "GLOSSARY.md").read_text(encoding="utf-8")
    assert "`exchange_info.refresh_s` of BX-CFG-17" in glossary
    assert "300 instead of 900" in glossary
    intel = (DOCS / "MARKET_INTELLIGENCE.md").read_text(encoding="utf-8")
    assert "900 in BX-CFG-17" in intel
    assert "every 60 s" in intel


def test_the_user_stream_silence_key_is_not_registered_here() -> None:
    """``stream.silence_timeout_s`` (BX-CFG-10, 200 s) is for the user stream of Phase 5."""
    assert "stream.silence_timeout_s" not in {key.name for key in k.REGISTERED_KEYS}
    glossary = (DOCS / "GLOSSARY.md").read_text(encoding="utf-8")
    assert "`stream.silence_timeout_s` of BX-CFG-10 belongs to the user stream" in glossary


@pytest.mark.parametrize("value", [60, 300, 3600])
def test_a_refresh_inside_the_range_loads(value: int) -> None:
    settings = build_settings(valid_bootstrap(), [row(k.DATA_EXCHANGE_INFO_REFRESH_S, str(value))])
    assert settings.values[REFRESH] == value


@pytest.mark.parametrize("value", ["59", "0", "-1", "3601"])
def test_a_refresh_outside_the_range_is_refused(value: str) -> None:
    error = refused([row(k.DATA_EXCHANGE_INFO_REFRESH_S, value)])
    assert error.kinds == {IssueKind.INVALID_VALUE}


@pytest.mark.parametrize("value", ['"300"', "300.0", "true"])
def test_a_refresh_of_the_wrong_type_is_refused(value: str) -> None:
    error = refused([row(k.DATA_EXCHANGE_INFO_REFRESH_S, value)])
    assert error.kinds <= {IssueKind.WRONG_TYPE, IssueKind.INVALID_VALUE}
    assert error.kinds


def test_the_hub_settings_are_built_from_the_loaded_settings() -> None:
    settings = build_settings(valid_bootstrap(), [row(k.DATA_EXCHANGE_INFO_REFRESH_S, "120")])
    built = MarketSettings.from_values(settings.values)
    assert built.exchange_info_refresh_s == 120
    assert set(SETTINGS_KEYS) <= set(settings.values)


def test_the_defaults_alone_are_consistent() -> None:
    built = MarketSettings.from_values(build_settings(valid_bootstrap()).values)
    assert built.exchange_info_refresh_s == 300
    assert built.coinm_host is StreamHost.DSTREAM
    assert (built.markprice_speed_s, built.depth_speed_ms) == (1, 100)
    assert built.compression is True
    assert built.rotate_after_h == 23
    assert (built.backoff_initial_ms, built.backoff_max_ms) == (1000, 60_000)
    assert (built.reconnect_max_per_h, built.silence_abort_s) == (30, 15)


# --- the stream keys of task T11 ---------------------------------------------------------------


@pytest.mark.parametrize(("value", "host"), [('"fstream"', "fstream"), ('"dstream"', "dstream")])
def test_the_coinm_host_takes_the_two_hosts_and_nothing_else(value: str, host: str) -> None:
    settings = build_settings(valid_bootstrap(), [row(k.STREAM_COINM_HOST, value)])
    assert settings.values["stream.coinm_host"] == StreamHost(host)
    assert MarketSettings.from_values(settings.values).coinm_host is StreamHost(host)


@pytest.mark.parametrize("value", ['"api"', '"FSTREAM"', "1", "true", '""'])
def test_the_coinm_host_refuses_everything_else(value: str) -> None:
    assert refused([row(k.STREAM_COINM_HOST, value)]).kinds


def test_the_mark_price_speed_is_one_or_three_seconds() -> None:
    one = build_settings(valid_bootstrap(), [row(k.STREAM_MARKPRICE_SPEED_S, '"1"')])
    assert MarketSettings.from_values(one.values).markprice_speed_s == 1
    three = [
        row(k.STREAM_MARKPRICE_SPEED_S, '"3"'),
        row(k.DATA_MAX_AGE_MARK_MS, "7000"),  # MI-Q01: the age for a 3 s push
        row(k.DATA_CONN_SILENCE_MS, "3500"),  # wire finding W1: its canary is silent up to 3.3 s
    ]
    assert MarketSettings.from_values(rows_values(three)).markprice_speed_s == 3
    assert refused([row(k.STREAM_MARKPRICE_SPEED_S, '"3"')]).kinds == {IssueKind.CONTRADICTION}


def rows_values(rows: Sequence[ConfigRow]) -> dict[str, object]:
    return dict(build_settings(valid_bootstrap(), rows).values)


@pytest.mark.parametrize("value", ['"2"', '"5"', "1", "3", '"1s"', '""'])
def test_the_mark_price_speed_refuses_every_other_value(value: str) -> None:
    assert refused([row(k.STREAM_MARKPRICE_SPEED_S, value)]).kinds


@pytest.mark.parametrize("value", ['"100"', '"250"', '"500"'])
def test_the_depth_speed_takes_the_three_speeds(value: str) -> None:
    settings = build_settings(valid_bootstrap(), [row(k.STREAM_DEPTH_SPEED_MS, value)])
    assert MarketSettings.from_values(settings.values).depth_speed_ms == int(value.strip('"'))


@pytest.mark.parametrize("value", ['"50"', '"1000"', "100", '"100ms"'])
def test_the_depth_speed_refuses_every_other_value(value: str) -> None:
    assert refused([row(k.STREAM_DEPTH_SPEED_MS, value)]).kinds


@pytest.mark.parametrize("value", [1, 12, 23, 24])
def test_a_rotation_age_up_to_24_hours_loads(value: int) -> None:
    settings = build_settings(valid_bootstrap(), [row(k.STREAM_ROTATE_AFTER_H, str(value))])
    assert MarketSettings.from_values(settings.values).rotate_after_h == value


@pytest.mark.parametrize("value", ["0", "-1", "25", "48", "23.5", '"23"', "true"])
def test_a_rotation_age_outside_one_to_24_hours_is_refused(value: str) -> None:
    assert refused([row(k.STREAM_ROTATE_AFTER_H, value)]).kinds


@pytest.mark.parametrize(
    "key",
    [
        k.STREAM_RECONNECT_BACKOFF_INITIAL_MS,
        k.STREAM_RECONNECT_BACKOFF_MAX_MS,
        k.STREAM_RECONNECT_MAX_PER_H,
        k.STREAM_SILENCE_ABORT_S,
    ],
    ids=lambda key: key.name,
)
@pytest.mark.parametrize("value", ["0", "-5", "1.5", '"5"', "false"])
def test_the_timing_keys_are_positive_integers(key: AnyKey, value: str) -> None:
    assert refused([row(key, value)]).kinds


def test_the_compression_switch_is_a_boolean() -> None:
    settings = build_settings(valid_bootstrap(), [row(k.STREAM_COMPRESSION, "false")])
    assert MarketSettings.from_values(settings.values).compression is False
    assert refused([row(k.STREAM_COMPRESSION, '"false"')]).kinds
    assert refused([row(k.STREAM_COMPRESSION, "0")]).kinds


# --- the rules between the stream timings ---------------------------------------------------------


def values_with(**overrides: object) -> dict[str, object]:
    """The default settings with some values replaced (by underscore name: a.b.c is a__b__c)."""
    values = dict(build_settings(valid_bootstrap()).values)
    values.update({name.replace("__", "."): value for name, value in overrides.items()})
    return values


def test_the_abort_must_come_after_the_silence_verdict() -> None:
    assert check_consistency(values_with(stream__silence_abort_s=4)) == []
    for seconds in (3, 2, 1):
        issues = check_consistency(values_with(stream__silence_abort_s=seconds))
        assert [(issue.kind, issue.key) for issue in issues] == [
            (IssueKind.CONTRADICTION, "stream.silence_abort_s")
        ]
        assert "longer than data.conn_silence_ms" in issues[0].detail
    assert refused([row(k.STREAM_SILENCE_ABORT_S, "3")]).kinds == {IssueKind.CONTRADICTION}


def test_a_longer_silence_verdict_moves_the_abort_limit_with_it() -> None:
    longer = {"data__conn_silence_ms": 20_000, "data__first_msg_deadline_ms": 30_000}
    issues = check_consistency(values_with(**longer))
    assert [issue.key for issue in issues] == ["stream.silence_abort_s"]
    assert check_consistency(values_with(**longer, stream__silence_abort_s=21)) == []


def test_the_first_wait_cannot_exceed_the_longest_wait() -> None:
    issues = check_consistency(values_with(stream__reconnect__backoff_initial_ms=70_000))
    assert [(issue.kind, issue.key) for issue in issues] == [
        (IssueKind.CONTRADICTION, "stream.reconnect.backoff_initial_ms")
    ]
    assert check_consistency(values_with(stream__reconnect__backoff_initial_ms=60_000)) == []
    assert refused([row(k.STREAM_RECONNECT_BACKOFF_INITIAL_MS, "70000")]).kinds == {
        IssueKind.CONTRADICTION
    }


def test_the_rules_of_the_stream_timings_wait_for_their_keys() -> None:
    assert check_consistency({"stream.silence_abort_s": 1}) == []
    assert check_consistency({k.DATA_CONN_SILENCE_MS.name: 100_000}) == []
    assert check_consistency({"stream.reconnect.backoff_initial_ms": 5}) == []
    assert (
        check_consistency({"stream.silence_abort_s": True, k.DATA_CONN_SILENCE_MS.name: 3000}) == []
    )


def test_the_hub_settings_refuse_a_first_wait_above_the_longest_wait() -> None:
    values = values_with(stream__reconnect__backoff_initial_ms=61_000)
    with pytest.raises(ValueError, match="backoff_initial_ms"):
        MarketSettings.from_values(values)


# --- the book keys of task T12 --------------------------------------------------------------------


def test_the_book_defaults_alone_are_consistent_and_build_the_hub_settings() -> None:
    built = MarketSettings.from_values(build_settings(valid_bootstrap()).values)
    assert built.book_snapshot_limit == 1000
    assert built.book_max_symbols == 25
    assert (built.book_max_resyncs_per_hour, built.book_resync_cooloff_s) == (6, 600)
    assert (built.book_align_deadline_s, built.book_verify_max_age_s) == (30, 180)
    assert built.book_min_levels == 10
    assert built.book_watch_symbols == ()


@pytest.mark.parametrize("limit", ["5", "10", "20", "50", "100", "500", "1000"])
def test_the_snapshot_limit_takes_the_seven_limits_of_the_exchange(limit: str) -> None:
    rows = [row(k.BOOK_SNAPSHOT_LIMIT, f'"{limit}"'), row(k.BOOK_MIN_LEVELS, "1")]
    settings = build_settings(valid_bootstrap(), rows)
    assert MarketSettings.from_values(settings.values).book_snapshot_limit == int(limit)


@pytest.mark.parametrize("value", ['"7"', '"2000"', "100", '"100ms"', '""', "true"])
def test_the_snapshot_limit_refuses_every_other_value(value: str) -> None:
    assert refused([row(k.BOOK_SNAPSHOT_LIMIT, value)]).kinds


def test_a_snapshot_limit_below_twice_the_minimum_levels_is_a_contradiction() -> None:
    """Chunk A hand-off H2-F5: limit 5 with min_levels 10 can never join."""
    assert refused([row(k.BOOK_SNAPSHOT_LIMIT, '"5"')]).kinds == {IssueKind.CONTRADICTION}
    assert refused([row(k.BOOK_SNAPSHOT_LIMIT, '"10"')]).kinds == {IssueKind.CONTRADICTION}
    assert refused([row(k.BOOK_MIN_LEVELS, "501")]).kinds == {IssueKind.CONTRADICTION}
    ok = build_settings(valid_bootstrap(), [row(k.BOOK_SNAPSHOT_LIMIT, '"20"')])
    assert ok.values["book.snapshot_limit"].value == "20"  # type: ignore[attr-defined]
    ok = build_settings(valid_bootstrap(), [row(k.BOOK_MIN_LEVELS, "500")])
    assert ok.values["book.min_levels"] == 500


def test_a_book_lifetime_not_longer_than_the_proof_cadence_is_a_contradiction() -> None:
    """60 s interval + 4 s round trip limit + 1 s verdict period = 65 s: 65 is refused, 66 is not"""
    assert check_consistency(values_with()) == []
    for seconds in (1, 60, 65):
        issues = check_consistency(values_with(book__verify_max_age_s=seconds))
        assert [(issue.kind, issue.key) for issue in issues] == [
            (IssueKind.CONTRADICTION, "book.verify_max_age_s")
        ]
        assert "longer than data.verify_interval_s" in issues[0].detail
    assert check_consistency(values_with(book__verify_max_age_s=66)) == []
    assert refused([row(k.BOOK_VERIFY_MAX_AGE_S, "65")]).kinds == {IssueKind.CONTRADICTION}
    assert (
        build_settings(valid_bootstrap(), [row(k.BOOK_VERIFY_MAX_AGE_S, "66")]).values[
            "book.verify_max_age_s"
        ]
        == 66
    )


def test_a_slower_proof_interval_or_round_trip_limit_moves_the_book_lifetime_limit() -> None:
    slower = {"data__verify_interval_s": 100, "data__verify_max_age_s": 400}
    assert check_consistency(values_with(**slower, book__verify_max_age_s=106)) == []
    issues = check_consistency(values_with(**slower, book__verify_max_age_s=105))
    assert [issue.key for issue in issues] == ["book.verify_max_age_s"]
    slow_round_trip = {"data__rest_rtt_fail_ms": 10_000, "data__rest_rtt_warn_ms": 2_000}
    assert [
        issue.key
        for issue in check_consistency(values_with(**slow_round_trip, book__verify_max_age_s=71))
    ] == ["book.verify_max_age_s"]
    assert check_consistency(values_with(**slow_round_trip, book__verify_max_age_s=72)) == []


def test_the_rule_between_the_book_lifetime_and_the_proofs_waits_for_its_keys() -> None:
    assert check_consistency({"book.verify_max_age_s": 1}) == []
    assert check_consistency({"book.verify_max_age_s": 1, "data.verify_interval_s": 60}) == []
    assert check_consistency({"data.verify_interval_s": 600, "data.rest_rtt_fail_ms": 4000}) == []
    assert (
        check_consistency(
            {
                "book.verify_max_age_s": True,
                "data.verify_interval_s": 60,
                "data.rest_rtt_fail_ms": 4000,
            }
        )
        == []
    )


def test_the_rule_between_the_limit_and_the_levels_waits_for_its_keys() -> None:
    assert check_consistency({"book.snapshot_limit": "5"}) == []
    assert check_consistency({"book.min_levels": 900}) == []
    values = values_with(book__min_levels=10)
    values["book.snapshot_limit"] = BookSnapshotLimit.LEVELS_10
    issues = check_consistency(values)
    assert [(issue.kind, issue.key) for issue in issues] == [
        (IssueKind.CONTRADICTION, "book.snapshot_limit")
    ]
    assert "at least 2 times book.min_levels" in issues[0].detail


@pytest.mark.parametrize(
    ("key", "good", "bad"),
    [
        (k.BOOK_MAX_SYMBOLS, ["1", "25", "100"], ["0", "-1", "101", "1.5", '"25"', "true"]),
        (k.BOOK_MAX_RESYNCS_PER_HOUR, ["1", "6"], ["0", "-1", "6.5", '"6"', "false"]),
        (k.BOOK_RESYNC_COOLOFF_S, ["1", "600"], ["0", "-1", '"600"']),
        (k.BOOK_ALIGN_DEADLINE_S, ["1", "30"], ["0", "-1", '"30"']),
        (k.BOOK_VERIFY_MAX_AGE_S, ["66", "180"], ["0", "-1", '"180"']),  # 66: the proof cadence
        (k.BOOK_MIN_LEVELS, ["1", "10", "500"], ["0", "-1", "1001", "true", '"10"']),
    ],
    ids=lambda item: getattr(item, "name", None),
)
def test_the_book_numbers_are_positive_integers_inside_their_range(
    key: AnyKey, good: list[str], bad: list[str]
) -> None:
    for value in good:
        rows = [row(key, value)]
        if key is k.BOOK_MAX_SYMBOLS and value == "100":
            # 100 snapshots of 1000 levels (weight 20) are more than the share of the pool: the
            # reserve of the urgent reads needs the lighter snapshots (hardening finding H6-F1)
            rows.append(row(k.BOOK_SNAPSHOT_LIMIT, '"100"'))
        build_settings(valid_bootstrap(), rows)
    for value in bad:
        assert refused([row(key, value)]).kinds, value


def test_the_watch_symbols_are_a_bounded_text_and_may_not_exceed_the_symbol_limit() -> None:
    settings = build_settings(
        valid_bootstrap(), [row(k.BOOK_WATCH_SYMBOLS, '"BTCUSDT, ETHUSDT,BTCUSD_PERP"')]
    )
    assert MarketSettings.from_values(settings.values).book_watch_symbols == (
        "BTCUSDT",
        "ETHUSDT",
        "BTCUSD_PERP",
    )
    assert refused([row(k.BOOK_WATCH_SYMBOLS, '"' + "A" * 513 + '"')]).kinds
    assert refused([row(k.BOOK_WATCH_SYMBOLS, "5")]).kinds
    names = ",".join(f"S{index}USDT" for index in range(4))
    rows = [row(k.BOOK_WATCH_SYMBOLS, f'"{names}"'), row(k.BOOK_MAX_SYMBOLS, "3")]
    assert refused(rows).kinds == {IssueKind.CONTRADICTION}
    rows = [row(k.BOOK_WATCH_SYMBOLS, f'"{names}"'), row(k.BOOK_MAX_SYMBOLS, "4")]
    assert build_settings(valid_bootstrap(), rows).values["book.watch_symbols"] == names


def test_the_rule_between_the_watch_symbols_and_the_limit_counts_each_symbol_once() -> None:
    assert check_consistency({"book.watch_symbols": "A,A,A", "book.max_symbols": 1}) == []
    assert check_consistency({"book.watch_symbols": "A,B", "book.max_symbols": 1})
    assert check_consistency({"book.watch_symbols": " , ,", "book.max_symbols": 1}) == []
    assert check_consistency({"book.watch_symbols": "A,B"}) == []


def test_the_book_defaults_are_the_phase_3_design() -> None:
    assert k.BOOK_SNAPSHOT_LIMIT.default.value == BookSnapshotLimit.LEVELS_1000
    assert k.BOOK_MAX_SYMBOLS.default.value == 25
    assert k.BOOK_MAX_RESYNCS_PER_HOUR.default.value == 6
    assert k.BOOK_RESYNC_COOLOFF_S.default.value == 600
    assert k.BOOK_ALIGN_DEADLINE_S.default.value == 30
    assert k.BOOK_VERIFY_MAX_AGE_S.default.value == 180
    assert k.BOOK_MIN_LEVELS.default.value == 10
    assert k.BOOK_WATCH_SYMBOLS.default.value == ""
