"""MarketSettings: built from registry values, refused when a key is missing, no own default."""

from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.marketdata.support import REGISTRY_VALUES, make_settings
from trader.config.keys import PHASE_3_HUB_KEYS
from trader.config.vocab import BookSnapshotLimit, DepthSpeed, MarkPriceSpeed
from trader.marketdata.settings import SETTINGS_KEYS, MarketSettings, parse_symbol_list
from trader_domain.market_models import StreamHost

KEY = "data.exchange_info.refresh_s"


def test_the_settings_come_from_the_registry_defaults() -> None:
    settings = MarketSettings.from_values(REGISTRY_VALUES)
    assert settings.exchange_info_refresh_s == 300
    assert make_settings() == settings


def test_every_row_of_the_key_table_is_a_registered_hub_key() -> None:
    assert set(SETTINGS_KEYS) == {key.name for key in PHASE_3_HUB_KEYS}
    assert set(SETTINGS_KEYS.values()) == set(MarketSettings.model_fields)


def test_a_missing_key_is_refused_and_named() -> None:
    values = {name: value for name, value in REGISTRY_VALUES.items() if name != KEY}
    with pytest.raises(ValueError, match=r"data\.exchange_info\.refresh_s"):
        MarketSettings.from_values(values)
    with pytest.raises(ValueError, match="missing"):
        MarketSettings.from_values({})


def test_other_keys_are_ignored() -> None:
    settings = MarketSettings.from_values({**REGISTRY_VALUES, "sec.isolation.level": "L1"})
    assert settings == make_settings()


@pytest.mark.parametrize("bad", [0, -1, True, 300.0, "300", None])
def test_a_value_that_is_not_a_positive_int_is_refused(bad: Any) -> None:
    with pytest.raises(ValidationError):
        MarketSettings.from_values({**REGISTRY_VALUES, KEY: bad})


def test_the_class_holds_no_default_of_its_own() -> None:
    with pytest.raises(ValidationError):
        MarketSettings()  # type: ignore[call-arg]
    assert all(field.is_required() for field in MarketSettings.model_fields.values())


def test_the_settings_are_frozen_and_refuse_unknown_fields() -> None:
    settings = make_settings()
    with pytest.raises(ValidationError):
        settings.exchange_info_refresh_s = 1  # type: ignore[misc]
    with pytest.raises(ValidationError):
        MarketSettings.model_validate({"exchange_info_refresh_s": 300, "other": 1})


# --- the stream keys of task T11 -----------------------------------------------------------------


def test_the_stream_settings_come_from_the_registry_defaults() -> None:
    settings = make_settings()
    assert settings.coinm_host is StreamHost.DSTREAM
    assert (settings.markprice_speed_s, settings.depth_speed_ms) == (1, 100)
    assert settings.compression is True
    assert settings.rotate_after_h == 23
    assert (settings.backoff_initial_ms, settings.backoff_max_ms) == (1000, 60_000)
    assert (settings.reconnect_max_per_h, settings.silence_abort_s) == (30, 15)


def test_every_stream_key_has_a_field_and_the_table_holds_exactly_the_registered_keys() -> None:
    streams = {name for name in SETTINGS_KEYS if name.startswith("stream.")}
    assert len(streams) == 9
    assert len(set(SETTINGS_KEYS.values())) == len(SETTINGS_KEYS)


@pytest.mark.parametrize(
    ("key", "good", "bad"),
    [
        ("stream.rotate_after_h", [1, 12, 23, 24], [0, -1, 25, 48, True, 23.0, "23"]),
        ("stream.reconnect.max_per_h", [1, 30, 1000], [0, -3, True, 1.5, "30"]),
        ("stream.silence_abort_s", [1, 15, 600], [0, -1, True, 15.5, "15"]),
        ("stream.reconnect.backoff_initial_ms", [1, 1000, 60_000], [0, -1, True, 1.5, "1000"]),
        ("stream.compression", [True, False], [1, 0, "true", None]),
    ],
)
def test_a_stream_value_outside_its_range_or_of_the_wrong_type_is_refused(
    key: str, good: list[Any], bad: list[Any]
) -> None:
    for value in good:
        MarketSettings.from_values({**REGISTRY_VALUES, key: value})
    for value in bad:
        with pytest.raises(ValidationError):
            MarketSettings.from_values({**REGISTRY_VALUES, key: value})


def test_the_first_wait_may_not_exceed_the_longest_wait() -> None:
    values = {**REGISTRY_VALUES, "stream.reconnect.backoff_max_ms": 500}
    with pytest.raises(ValidationError, match="backoff_initial_ms"):
        MarketSettings.from_values(values)
    equal = {**REGISTRY_VALUES, "stream.reconnect.backoff_max_ms": 1000}
    assert MarketSettings.from_values(equal).backoff_max_ms == 1000


def test_the_speeds_are_numbers_made_of_the_enum_members_or_their_texts() -> None:
    assert (
        MarketSettings.from_values(
            {**REGISTRY_VALUES, "stream.markprice_speed_s": "3"}
        ).markprice_speed_s
        == 3
    )
    assert (
        MarketSettings.from_values(
            {**REGISTRY_VALUES, "stream.markprice_speed_s": 3}
        ).markprice_speed_s
        == 3
    )
    three = MarketSettings.from_values(
        {**REGISTRY_VALUES, "stream.markprice_speed_s": MarkPriceSpeed.THREE_SECONDS}
    )
    assert three.markprice_speed_s == 3
    half = MarketSettings.from_values(
        {**REGISTRY_VALUES, "stream.depth_speed_ms": DepthSpeed.MS_500}
    )
    assert half.depth_speed_ms == 500


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("stream.markprice_speed_s", ["2", 2, "0", "1s", "", 1.0, True, None]),
        ("stream.depth_speed_ms", ["50", 50, "1000", "100ms", "", 100.0, None]),
        ("stream.coinm_host", ["fstream", "api", 1, None, "dstream"]),
    ],
)
def test_a_speed_or_host_that_the_exchange_does_not_offer_is_refused(
    key: str, bad: list[Any]
) -> None:
    for value in bad:
        with pytest.raises(ValidationError):
            MarketSettings.from_values({**REGISTRY_VALUES, key: value})


def test_the_coin_m_host_takes_the_two_members_of_the_enum() -> None:
    for host in StreamHost:
        built = MarketSettings.from_values({**REGISTRY_VALUES, "stream.coinm_host": host})
        assert built.coinm_host is host


# --- the book keys of task T12 -------------------------------------------------------------------


def test_the_book_settings_come_from_the_registry_defaults() -> None:
    settings = make_settings()
    assert settings.book_snapshot_limit == 1000
    assert settings.book_max_symbols == 25
    assert (settings.book_max_resyncs_per_hour, settings.book_resync_cooloff_s) == (6, 600)
    assert (settings.book_align_deadline_s, settings.book_verify_max_age_s) == (30, 180)
    assert settings.book_min_levels == 10
    assert settings.book_watch_symbols == ()  # empty: the reference set


def test_there_are_eight_book_keys_and_each_has_a_field() -> None:
    books = {name for name in SETTINGS_KEYS if name.startswith("book.")}
    assert len(books) == 8
    assert {SETTINGS_KEYS[name] for name in books} <= set(MarketSettings.model_fields)


@pytest.mark.parametrize("limit", ["5", "10", "20", "50", "100", "500", "1000"])
def test_the_snapshot_limit_takes_the_seven_limits_of_the_exchange(limit: str) -> None:
    values = {
        **REGISTRY_VALUES,
        "book.snapshot_limit": BookSnapshotLimit(limit),
        "book.min_levels": 1,
    }
    assert MarketSettings.from_values(values).book_snapshot_limit == int(limit)
    assert MarketSettings.from_values(
        {**values, "book.snapshot_limit": limit}
    ).book_snapshot_limit == int(limit)


@pytest.mark.parametrize("bad", ["7", 7, "2000", 250, "", "100ms", None, True, 100.0])
def test_a_snapshot_limit_the_exchange_does_not_offer_is_refused(bad: Any) -> None:
    with pytest.raises(ValidationError):
        MarketSettings.from_values(
            {**REGISTRY_VALUES, "book.snapshot_limit": bad, "book.min_levels": 1}
        )


def test_a_snapshot_must_hold_at_least_twice_the_minimum_levels() -> None:
    """Chunk A hand-off H2-F5: limit 5 with 10 levels never joins, limit 10 turns THIN at once."""
    base = {**REGISTRY_VALUES}
    for limit, levels in (("5", 10), ("10", 10), ("20", 11), ("500", 251)):
        with pytest.raises(ValidationError, match="twice"):
            MarketSettings.from_values(
                {**base, "book.snapshot_limit": limit, "book.min_levels": levels}
            )
    for limit, levels in (("20", 10), ("10", 5), ("1000", 500)):
        built = MarketSettings.from_values(
            {**base, "book.snapshot_limit": limit, "book.min_levels": levels}
        )
        assert built.book_snapshot_limit == int(limit)


def test_the_watch_symbols_are_a_comma_separated_text() -> None:
    values = {**REGISTRY_VALUES, "book.watch_symbols": " BTCUSDT, ETHUSDT ,,BTCUSD_PERP,ETHUSDT "}
    assert MarketSettings.from_values(values).book_watch_symbols == (
        "BTCUSDT",
        "ETHUSDT",
        "BTCUSD_PERP",
    )
    assert parse_symbol_list("") == ()
    assert parse_symbol_list(" , ") == ()
    assert parse_symbol_list(5) == 5  # not a text: left for the strict model to refuse


@pytest.mark.parametrize("bad", ["BTC USDT", "x" * 65, "A\tB"])
def test_a_watch_symbol_that_is_not_a_symbol_is_refused(bad: str) -> None:
    with pytest.raises(ValidationError, match="not a symbol"):
        MarketSettings.from_values({**REGISTRY_VALUES, "book.watch_symbols": f"BTCUSDT,{bad}"})


def test_more_watch_symbols_than_the_limit_are_refused() -> None:
    names = ",".join(f"S{index}USDT" for index in range(4))
    with pytest.raises(ValidationError, match="book_max_symbols"):
        MarketSettings.from_values(
            {**REGISTRY_VALUES, "book.watch_symbols": names, "book.max_symbols": 3}
        )
    built = MarketSettings.from_values(
        {**REGISTRY_VALUES, "book.watch_symbols": names, "book.max_symbols": 4}
    )
    assert len(built.book_watch_symbols) == 4


def test_a_symbol_twice_in_the_model_is_refused() -> None:
    fields = make_settings().model_dump()
    with pytest.raises(ValidationError, match="twice"):
        MarketSettings.model_validate({**fields, "book_watch_symbols": ("BTCUSDT", "BTCUSDT")})


@pytest.mark.parametrize(
    ("key", "good", "bad"),
    [
        ("book.max_symbols", [1, 25, 100], [0, -1, 101, True, 25.0, "25"]),
        ("book.max_resyncs_per_hour", [1, 6, 1000], [0, -1, True, 6.5, "6"]),
        ("book.resync_cooloff_s", [1, 600], [0, -1, True, "600"]),
        ("book.align_deadline_s", [1, 30], [0, -1, True, "30"]),
        ("book.verify_max_age_s", [1, 180], [0, -1, True, "180"]),
        ("book.min_levels", [1, 10, 500], [0, -1, 1001, True, "10"]),
    ],
)
def test_a_book_number_outside_its_range_or_of_the_wrong_type_is_refused(
    key: str, good: list[Any], bad: list[Any]
) -> None:
    for value in good:
        extra = {"book.snapshot_limit": BookSnapshotLimit.LEVELS_1000}
        MarketSettings.from_values({**REGISTRY_VALUES, **extra, key: value})
    for value in bad:
        with pytest.raises(ValidationError):
            MarketSettings.from_values({**REGISTRY_VALUES, key: value})


def test_the_book_policy_carries_the_two_thresholds_of_the_verdict() -> None:
    policy = make_settings(book_verify_max_age_s=90, book_max_resyncs_per_hour=3).book_policy()
    assert (policy.verify_max_age_s, policy.max_resyncs_per_hour) == (90, 3)
