def edit(path, pairs):
    s = open(path, encoding="utf-8", newline="").read()
    for old, new in pairs:
        assert old in s, (path, old[:70])
        s = s.replace(old, new, 1)
    open(path, "w", encoding="utf-8", newline="").write(s)


def append(path, text):
    s = open(path, encoding="utf-8", newline="").read()
    open(path, "w", encoding="utf-8", newline="").write(s.rstrip("\n") + "\n" + text)


# --- resync: R2, R4, R5 ------------------------------------------------------------------------
append(
    "tests/unit/marketdata/test_resync.py",
    '''

def test_a_common_cause_gives_back_every_rebuild_of_the_burst_not_only_one() -> None:
    policy = make()
    now = 1_000 * S
    ask(policy, "S0", now, 10)
    ask(policy, "S0", now + S, 10)  # the same book broke twice inside the burst
    assert policy.in_window("S0", now + S) == 2
    for index in range(1, 5):
        ask(policy, f"S{index}", now + (index + 1) * S, 10)
    assert policy.in_window("S0", now + 6 * S) == 0


def test_the_burst_needs_at_least_two_broken_books_however_small_the_fraction() -> None:
    policy = make(fraction=0.5)
    first = policy.request("A", LINK, 1_000 * S, 2)  # one of two is exactly half: still one book
    assert first.common_cause is False
    second = policy.request("B", LINK, 1_001 * S, 2)
    assert second.common_cause is True
    tiny = make(fraction=0.01)
    assert tiny.request("A", LINK, 1_000 * S, 100).common_cause is False


def test_a_break_on_another_link_does_not_make_a_common_cause_of_the_first() -> None:
    policy = make()
    policy.request("A0", "fstream/public", 1_000 * S, 2)
    other = policy.request("B0", "dstream/public", 1_001 * S, 2)
    assert other.common_cause is False  # one book of each link is not half of anything
    again = policy.request("A1", "fstream/public", 1_002 * S, 2)
    assert again.common_cause is True
    assert again.common_symbols == ("A0", "A1")
''',
)

# --- snapshots: S4, S6, the guard on the stop ---------------------------------------------------
edit(
    "tests/unit/marketdata/test_snapshots.py",
    [
        (
            "        if self.task is not None:\n            self.task.cancel()\n            await asyncio.gather(self.task, return_exceptions=True)\n            self.task = None",
            "        if self.task is not None:\n            self.task.cancel()\n            async with asyncio.timeout(5):  # a loop that does not stop is a failure, not a hang\n                await asyncio.gather(self.task, return_exceptions=True)\n            self.task = None",
        ),
    ],
)
append(
    "tests/unit/marketdata/test_snapshots.py",
    '''

def test_a_request_that_waited_for_its_turn_does_not_start_inside_a_refusal() -> None:
    """Two requests queue behind one slot; the first is answered 429 with 20 s; the second waits."""
    world = single_world()

    async def main() -> None:
        clock = world.world.clock
        waiter = VirtualWaiter(clock)  # type: ignore[arg-type]
        driver = Driver(clock, waiter)  # type: ignore[arg-type]
        rest = FakeDepthRest(clock, waiter, round_trip_ns=0)
        rest.serve(BTC, refusal(MarketRestFault.THROTTLED, 20), snapshot(100))
        scheduler = SnapshotScheduler(rest, clock, waiter, max_in_flight=1)

        def request(ticket: int) -> SnapshotRequest:
            return SnapshotRequest(
                ticket=ticket,
                symbol=BTC,
                venue=ContractVenue.USD_M,
                limit=1000,
                link=PUBLIC,
                generation=1,
                attempt=1,
                issued_mono_ns=clock.monotonic_ns(),
            )

        first = asyncio.create_task(scheduler.fetch(request(1), lambda _r: True))
        second = asyncio.create_task(scheduler.fetch(request(2), lambda _r: True))
        await driver.seconds(19)
        assert first.done()
        outcome = first.result()
        assert outcome is not None and outcome.fault is MarketRestFault.THROTTLED
        assert len(rest.calls) == 1  # the second request has not gone out
        assert not second.done()
        await driver.seconds(2)
        assert second.done()
        assert len(rest.calls) == 2
        assert rest.calls[1].started_ns - rest.calls[0].started_ns >= 20 * S

    run_async(main())


def test_prepare_of_a_generation_that_cannot_exist_is_false() -> None:
    world = single_world()
    world.build(BTC)

    async def main() -> None:
        hook, _, _ = hook_for(world)
        assert await hook.prepare(PUBLIC, 0) is False  # older than the active connection

    run_async(main())
''',
)

# --- hooks: I3 ---------------------------------------------------------------------------------------
append(
    "tests/unit/marketdata/test_book_hooks.py",
    '''

def test_a_link_that_is_still_connecting_is_not_restarted() -> None:
    rig = make_rig()
    answers: list[bool] = []

    async def scenario() -> None:
        rig.endpoint(FSTREAM_PUBLIC).stall()  # the connection is under way and never completes
        await rig.hold(3)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.CONNECTING
        answers.append(rig.supervisor.restart_link("fstream/public", 1, "too early"))
        await rig.hold(1)
        assert rig.status(FSTREAM_PUBLIC).last_failure is None
        rig.endpoint(FSTREAM_PUBLIC).release()
        await rig.hold(3)
        assert rig.status(FSTREAM_PUBLIC).phase is LinkPhase.LIVE

    run(rig, scenario)
    assert answers == [False]
''',
)
print("ok")
