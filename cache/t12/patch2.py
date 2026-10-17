def edit(path, pairs):
    s = open(path, encoding="utf-8", newline="").read()
    for old, new in pairs:
        assert old in s, (path, old[:70])
        s = s.replace(old, new, 1)
    open(path, "w", encoding="utf-8", newline="").write(s)


edit(
    "tests/unit/marketdata/bookkit.py",
    [
        (
            "itself, so every decision is visible and no task runs. ``FakeDepthRest`` is the REST port for the async\ntests: scripted snapshots and faults, a virtual round trip, and the number of calls in flight.",
            "itself, so every decision is visible and no task runs. ``FakeDepthRest`` is the REST port for\nthe async tests: scripted snapshots and faults, a virtual round trip, and the calls in flight.",
        ),
    ],
)
edit(
    "tests/unit/marketdata/test_resync.py",
    [
        (
            "refusal says until when; a second rebuild waits, a third waits longer; and breaks that hit most of the books\nof one link in the same few seconds are the connection's fault, so they are given back to the\nallowance and reported once.",
            "refusal says until when; a second rebuild waits, a third waits longer; and breaks that hit most\nof the books of one link in the same few seconds are the connection's fault, so they are given\nback to the allowance and reported once.",
        ),
    ],
)
edit(
    "tests/unit/marketdata/test_snapshots.py",
    [
        (
            "    def poll(self, now_mono_ns: int) -> Sequence[SnapshotRequest]:\n        self.polls += 1",
            "    def poll(self, now_mono_ns: int) -> Sequence[SnapshotRequest]:\n        del now_mono_ns\n        self.polls += 1",
        ),
        (
            "    def is_wanted(self, request: SnapshotRequest) -> bool:\n        return True",
            "    def is_wanted(self, request: SnapshotRequest) -> bool:\n        del request\n        return True",
        ),
        (
            "    def snapshot_arrived(self, request: SnapshotRequest, outcome: SnapshotOutcome) -> None:\n        self.answers += 1",
            "    def snapshot_arrived(self, request: SnapshotRequest, outcome: SnapshotOutcome) -> None:\n        del request, outcome\n        self.answers += 1",
        ),
    ],
)
edit(
    "tests/unit/marketdata/test_topcheck.py",
    [
        (
            'def ticker(\n    update_id: int, bid: str = "100", bid_qty: str = "5", ask: str = "101", ask_qty: str = "4"\n):  # type: ignore[no-untyped-def]\n',
            'def ticker(\n    update_id: int, bid: str = "100", bid_qty: str = "5", ask: str = "101", ask_qty: str = "4"\n) -> BookTop:\n',
        ),
        (
            '    """The wrong way (the latest ticker against the latest book) disagrees here, the right one does not."""',
            '    """The wrong way (latest ticker against latest book) disagrees here; the right one does not."""',
        ),
        ("from trader_domain.order_book import BookTopView", "from trader_domain.market_models import BookTop\nfrom trader_domain.order_book import BookTopView"),
    ],
)
print("ok")
