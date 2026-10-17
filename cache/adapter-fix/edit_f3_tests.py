import pathlib

p = pathlib.Path("tests/unit/binance_read/test_adapter_behaviour.py")
s = p.read_text(encoding="utf-8")

old1 = s[s.index("def test_a_failing_algo_store_fails_the_whole_read"):s.index("def test_a_parse_failure_in_either_store")]
new1 = '''def test_a_failing_normal_store_fails_the_whole_read_and_never_returns_the_algo_store_alone() -> (
    None
):
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(OPEN_ALGO, response([fixtures.algo_row()]))
        rig.transport.on(OPEN_ORDERS, response(b"", status=500))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.open_orders()
        assert raised.value.operation == "working_orders"
        assert rig.transport.paths() == [OPEN_ALGO, OPEN_ORDERS]

    asyncio.run(scenario())


def test_a_failing_algo_store_stops_before_the_normal_store_is_asked() -> None:
    async def scenario() -> None:
        rig = scripted_rig()
        adapter = await primed(rig)
        rig.transport.on(OPEN_ALGO, response(fixtures.error_body(-1003), status=429))
        rig.transport.on(OPEN_ORDERS, response([fixtures.order_row()]))
        with pytest.raises(ExchangeReadError) as raised:
            await adapter.open_orders()
        assert raised.value.operation == "working_algo_orders"
        assert rig.transport.paths() == [OPEN_ALGO]

    asyncio.run(scenario())


'''
s = s.replace(old1, new1)

old2 = '''        assert rig.transport.paths() == [OPEN_ORDERS]  # the second request was never sent
'''
new2 = '''        assert rig.transport.paths() == [OPEN_ALGO]  # the second request was never sent
'''
assert old2 in s
s = s.replace(old2, new2)

old3 = '''# --- symbols ------------------------------------------------------------------------------------
'''
new3 = '''# --- a stop that triggers between the two reads is never in neither (F3) ----------------------------


class StopLifecycle:
    """One protective stop that triggers at a chosen point of the two-store read.

    BX-ALG-10: a triggered conditional order becomes an ordinary order, so it leaves the algo
    store and enters the normal store. The stop here exists throughout; ``trigger_after`` names the
    request after which it triggers (``None``: it never triggers during the read).
    """

    def __init__(self, trigger_after: str | None) -> None:
        self.trigger_after = trigger_after
        self.triggered = False
        self.order = []  # type: list[str]

    def _answer(self, path: str, before: list[dict[str, Any]], after: list[dict[str, Any]]) -> Any:
        self.order.append(path)
        body = after if self.triggered else before
        if self.trigger_after == path:
            self.triggered = True  # the stop fires right after this store was read
        return response(body)

    def algo(self, _: object) -> HttpResponse:
        return self._answer(OPEN_ALGO, [fixtures.algo_row(algo_id=2001)], [])

    def normal(self, _: object) -> HttpResponse:
        return self._answer(OPEN_ORDERS, [], [fixtures.order_row(order_id=9001)])


@pytest.mark.parametrize(
    ("trigger_after", "expected_algo", "expected_normal"),
    [
        (None, 1, 0),  # no trigger: the stop is still conditional
        (OPEN_ALGO, 1, 1),  # fires BETWEEN the reads: seen in both stores, never in neither
        (OPEN_ORDERS, 1, 0),  # fires after the second read: seen once, as an algo order
    ],
    ids=["no-trigger", "between-the-reads", "after-both-reads"],
)
def test_a_stop_that_triggers_between_the_two_reads_is_seen_at_least_once(
    trigger_after: str | None, expected_algo: int, expected_normal: int
) -> None:
    async def scenario() -> tuple[int, int, list[str]]:
        rig = scripted_rig()
        adapter = await primed(rig)
        lifecycle = StopLifecycle(trigger_after)
        rig.transport.on(OPEN_ALGO, lifecycle.algo)
        rig.transport.on(OPEN_ORDERS, lifecycle.normal)
        working = await adapter.open_orders()
        return len(working.algo), len(working.normal), lifecycle.order

    algo_seen, normal_seen, order = asyncio.run(scenario())
    assert order == [OPEN_ALGO, OPEN_ORDERS]  # the algo store is read first
    assert algo_seen + normal_seen >= 1  # the stop is NEVER in neither store
    assert (algo_seen, normal_seen) == (expected_algo, expected_normal)


def test_a_stop_that_triggered_before_the_first_read_is_a_normal_order_only() -> None:
    async def scenario() -> tuple[int, int]:
        rig = scripted_rig()
        adapter = await primed(rig)
        lifecycle = StopLifecycle(None)
        lifecycle.triggered = True
        rig.transport.on(OPEN_ALGO, lifecycle.algo)
        rig.transport.on(OPEN_ORDERS, lifecycle.normal)
        working = await adapter.open_orders()
        return len(working.algo), len(working.normal)

    assert asyncio.run(scenario()) == (0, 1)


# --- symbols ------------------------------------------------------------------------------------
'''
assert old3 in s
s = s.replace(old3, new3, 1)
p.write_text(s, encoding="utf-8", newline="\n")
