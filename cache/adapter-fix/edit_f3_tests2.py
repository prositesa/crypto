import pathlib

p = pathlib.Path("tests/unit/binance_read/test_adapter_behaviour.py")
s = p.read_text(encoding="utf-8")
start = s.index("class StopLifecycle:")
end = s.index("def test_a_stop_that_triggered_before_the_first_read_is_a_normal_order_only")
new = '''class StopLifecycle:
    """One protective stop that triggers after a chosen number of store reads.

    BX-ALG-10: a triggered conditional order becomes an ordinary order, so it leaves the algo
    store and enters the normal store. The stop here exists throughout; it triggers right after
    request number ``trigger_after`` (0: before any read, 1: between the two reads, 2: after both,
    None: never). The position is counted, not named, so the same script is fair to either order.
    """

    def __init__(self, trigger_after: int | None) -> None:
        self.trigger_after = trigger_after
        self.requests: list[str] = []

    @property
    def triggered(self) -> bool:
        return self.trigger_after is not None and len(self.requests) >= self.trigger_after

    def _answer(
        self, path: str, before: list[dict[str, Any]], after: list[dict[str, Any]]
    ) -> HttpResponse:
        body = after if self.triggered else before
        self.requests.append(path)
        return response(body)

    def algo(self, _: object) -> HttpResponse:
        return self._answer(OPEN_ALGO, [fixtures.algo_row(algo_id=2001)], [])

    def normal(self, _: object) -> HttpResponse:
        return self._answer(OPEN_ORDERS, [], [fixtures.order_row(order_id=9001)])


@pytest.mark.parametrize(
    ("trigger_after", "expected_algo", "expected_normal"),
    [
        (None, 1, 0),  # no trigger: the stop is still conditional
        (0, 0, 1),  # triggered before the first read: an ordinary order only
        (1, 1, 1),  # fires BETWEEN the reads: seen in both stores, never in neither
        (2, 1, 0),  # fires after the second read: seen once, as an algo order
    ],
    ids=["no-trigger", "before-the-reads", "between-the-reads", "after-both-reads"],
)
def test_a_stop_that_triggers_between_the_two_reads_is_seen_at_least_once(
    trigger_after: int | None, expected_algo: int, expected_normal: int
) -> None:
    async def scenario() -> tuple[int, int, list[str]]:
        rig = scripted_rig()
        adapter = await primed(rig)
        lifecycle = StopLifecycle(trigger_after)
        rig.transport.on(OPEN_ALGO, lifecycle.algo)
        rig.transport.on(OPEN_ORDERS, lifecycle.normal)
        working = await adapter.open_orders()
        return len(working.algo), len(working.normal), lifecycle.requests

    algo_seen, normal_seen, requests = asyncio.run(scenario())
    assert requests == [OPEN_ALGO, OPEN_ORDERS]  # the algo store is read first
    assert algo_seen + normal_seen >= 1  # the stop is NEVER in neither store
    assert (algo_seen, normal_seen) == (expected_algo, expected_normal)


'''
s = s[:start] + new + s[end:]
# the old "triggered before the first read" test is now a parameter case
i = s.index("def test_a_stop_that_triggered_before_the_first_read_is_a_normal_order_only")
j = s.index("# --- symbols ---")
s = s[:i] + s[j:]
p.write_text(s, encoding="utf-8", newline="\n")
