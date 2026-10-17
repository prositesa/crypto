

# --- a hostile body or header must not hide a throttle or a ban (SAFE-02) -------------------------

NS_PER_S = 1_000_000_000
RETRY_AFTER_600 = (("Retry-After", "600"),)


async def assert_blocked_locally(adapter: BinanceAdapter, rig: ScriptedRig, rule: str) -> None:
    """The next read is refused by the budget and nothing reaches the transport."""
    sent = len(rig.transport.requests)
    with pytest.raises(ExchangeReadError) as blocked:
        await adapter.account_config()
    assert blocked.value.outcome.rule == rule
    assert len(rig.transport.requests) == sent


def test_a_418_with_an_unrepresentable_number_in_the_body_still_bans_every_host() -> None:
    """The reviewed case: 3 of 3 requests reached the server and ``banned_until`` stayed None."""

    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG, response(HOSTILE_NUMBER_BODY, status=418, headers=RETRY_AFTER_600)
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        assert first.value.outcome.stop_all_requests
        snapshots = adapter.budget_snapshots()
        assert snapshots[HostKind.FUTURES].banned_until_mono_ns is not None
        assert snapshots[HostKind.SPOT].banned_until_mono_ns is not None
        await assert_blocked_locally(adapter, rig, "local:ban_active")
        rig.clock.advance_ns(601 * NS_PER_S)  # the Retry-After was honoured, not the default
        rig.transport.on(ACCOUNT_CONFIG, response(fixtures.account_config_body()))
        assert (await adapter.account_config()).fee_tier == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("status", [429, 403])
def test_a_throttle_status_with_an_unrepresentable_number_still_blocks_the_next_read(
    status: int,
) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG, response(HOSTILE_NUMBER_BODY, status=status, headers=RETRY_AFTER_600)
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        expected = OutcomeClass.RATE_LIMITED if status == 429 else OutcomeClass.INDETERMINATE
        assert first.value.outcome.outcome_class is expected
        await assert_blocked_locally(adapter, rig, "local:throttle_active")

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("status", "rule"), [(418, "local:ban_active"), (429, "local:throttle_active")]
)
def test_a_hostile_rate_limit_header_does_not_hide_a_429_or_a_418(status: int, rule: str) -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(
                fixtures.error_body(-1003),
                status=status,
                headers=((HOSTILE_HEADER, "5"), *RETRY_AFTER_600),
            ),
        )
        with pytest.raises(ExchangeReadError) as first:
            await adapter.account_config()
        assert first.value.outcome.outcome_class is OutcomeClass.RATE_LIMITED
        await assert_blocked_locally(adapter, rig, rule)

    asyncio.run(scenario())


def test_an_accepted_answer_with_a_hostile_rate_limit_header_is_still_data() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.account_config_body(), headers=((HOSTILE_HEADER, "5"),)),
        )
        assert (await adapter.account_config()).fee_tier == 0
        assert adapter.budget_snapshots()[HostKind.FUTURES].missing_weight_headers >= 1

    asyncio.run(scenario())


class _ReaderBugError(Exception):
    """Stands for any exception a header or body reader might raise on a hostile input."""


def _failing_header_reader(_: object) -> object:
    raise _ReaderBugError("LEAKCHECK-5512 part of the answer")


@pytest.mark.parametrize(
    ("status", "expected", "rule"),
    [
        (200, OutcomeClass.INDETERMINATE, "parse:unreadable_answer"),
        (500, OutcomeClass.INDETERMINATE, "parse:unreadable_answer"),
        (429, OutcomeClass.RATE_LIMITED, "http:429"),
        (418, OutcomeClass.RATE_LIMITED, "http:418"),
    ],
)
def test_any_exception_from_reading_the_answer_becomes_an_exchange_read_error(
    monkeypatch: pytest.MonkeyPatch, status: int, expected: OutcomeClass, rule: str
) -> None:
    """The safety net: the Protocol promises ``ExchangeReadError`` and nothing else."""

    async def scenario() -> ExchangeReadError:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(
            ACCOUNT_CONFIG,
            response(fixtures.account_config_body(), status=status, headers=RETRY_AFTER_600),
        )
        monkeypatch.setattr(
            "trader.adapters.binance.client.extract_rate_limit_headers", _failing_header_reader
        )
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.account_config()
        snapshot = adapter.budget_snapshots()[HostKind.FUTURES]
        if status == 418:
            assert snapshot.banned_until_mono_ns is not None  # told before anything was read
        elif status == 429:
            assert snapshot.throttled_until_mono_ns is not None
        return raised.value

    error = asyncio.run(scenario())
    assert error.outcome.outcome_class is expected
    assert error.outcome.rule == rule
    assert error.outcome.http_status == status
    assert "LEAKCHECK-5512" not in f"{error!s} {error!r} {error.outcome!r}"
