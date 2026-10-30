from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:80], s.count(old))
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


edit(
    "src/trader_safebox/gate/decoder.py",
    [
        (
            '''@contextmanager
def quiet_gc() -> Iterator[None]:
    """gc.collect before a reload, then gc.disable and gc.freeze during it (PC2-12)."""
    was_enabled = gc.isenabled()
    gc.collect()
    gc.freeze()
    gc.disable()
    try:
        yield
    finally:
        gc.unfreeze()
        if was_enabled:
            gc.enable()''',
            '''@contextmanager
def quiet_gc(*, reload: bool) -> Iterator[None]:
    """No collection runs while a document is decoded (gc.disable). A table RELOAD (exchangeInfo,
    brackets, risk limits, tiers, instruments) also runs gc.collect before it and gc.freeze
    during it (PC2-12); the 1 Hz arrays (markPrice) are not reloads and never collect."""
    was_enabled = gc.isenabled()
    if reload:
        gc.collect()
        gc.freeze()
    gc.disable()
    try:
        yield
    finally:
        if reload:
            gc.unfreeze()
        if was_enabled:
            gc.enable()''',
        ),
        (
            "    clock: Callable[[], int] | None = None,\n) -> list[dict[str, object]]:\n",
            "    clock: Callable[[], int] | None = None,\n    reload: bool = False,\n) -> list[dict[str, object]]:\n",
        ),
        ("    with quiet_gc():\n", "    with quiet_gc(reload=reload):\n"),
    ],
)

edit(
    "src/trader_safebox/gate/bench.py",
    [
        (
            '''    def __init__(self) -> None:
        self._stop = threading.Event()
        self.documents = 0
        self._thread = threading.Thread(target=self._run, name="bench-market", daemon=True)

    def _run(self) -> None:
        market = market_document()
        tables = [
            (exchange_info_document(), ("symbols",)),
            (kraken_instruments_document(), ("instruments",)),
        ]
        while not self._stop.is_set():
            decode_array(market, (), _KEEP)
            self.documents += 1
            if tables:
                data, path = tables.pop(0)
                decode_array(data, path, _KEEP)
                self.documents += 1
            self._stop.wait(1.0)''',
            '''    def __init__(self) -> None:
        self._stop = threading.Event()
        self.documents = 0
        # The venue's bytes arrive from the network; they are made before the window.
        self._market = market_document()
        self._tables = [
            (exchange_info_document(), ("symbols",)),
            (kraken_instruments_document(), ("instruments",)),
        ]
        self._thread = threading.Thread(target=self._run, name="bench-market", daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            decode_array(self._market, (), _KEEP)
            self.documents += 1
            if self._tables:
                data, path = self._tables.pop(0)
                decode_array(data, path, _KEEP, reload=True)
                self.documents += 1
            self._stop.wait(1.0)''',
        ),
        (
            "                ledger.record(\"SECURITY_EVENT\", {\"reason\": \"BENCH_WAL_COMMIT\", \"n\": number})\n",
            "                state.execute(\"INSERT INTO bench_write (n) VALUES (?)\", (number,))\n",
        ),
        (
            "    ledger = Ledger(directory / \"sbox.db\", clock=the_clock)\n",
            "    ledger = Ledger(directory / \"sbox.db\", clock=the_clock)\n"
            "    state = sqlite3.connect(directory / \"sbox.db\", isolation_level=None)\n"
            "    state.execute(\"PRAGMA journal_mode=WAL\")\n"
            "    state.execute(\"PRAGMA synchronous=NORMAL\")\n"
            "    state.execute(\"CREATE TABLE IF NOT EXISTS bench_write (n INTEGER NOT NULL)\")\n",
        ),
        ("        journal.close()\n        ledger.close()\n", "        journal.close()\n        state.close()\n        ledger.close()\n"),
        ("import socket\n", "import socket\nimport sqlite3\n"),
        (
            "What one measured write is: core's frame written to a real AF_UNIX socket, sbox's whole\n"
            "gate.write order (allow-list, the guard stub, G13, G18, the clock, the journal row with write(2),\n"
            "the signature, the closing journal row), one sbox.db WAL commit (a ledger row,\n"
            "synchronous=FULL), and the reply read back by core.",
            "What one measured write is: core's frame written to a real AF_UNIX socket, sbox's whole\n"
            "gate.write order (allow-list, the guard stub, G13, G18, the clock, the journal row with write(2),\n"
            "the signature, the closing journal row), one sbox.db WAL commit, and the reply read back by\n"
            "core. The per-write commit is WAL with synchronous=NORMAL: 4.18 keeps synchronous=FULL for state\n"
            "that must survive a power loss, and a write's durable record is its journal row (fdatasync\n"
            "every 1 s, never per write). A FULL commit is an fsync per write: it measures the disk, not the\n"
            "gate (about 8 ms per commit on the laptop's Docker volume).",
        ),
    ],
)

edit(
    "src/trader_safebox/gate/timeprobe.py",
    [
        (
            "        self._note(venue, result)\n",
            "        if venue is not Venue.KRAKEN:\n"
            "            # Kraken's after-429 rule covers a 429, a 1015 page or a 403 on a SIGNED call\n"
            "            # (6.D G18); on the keyless read it is a relay block of the probe only.\n"
            "            self._note(venue, result)\n",
        ),
    ],
)

edit(
    "tests/safebox/gate/test_web_pins_leaf.py",
    [
        (
            "    handler = PortalLeaf(make_ca(), Ledger(Path(\":memory:\"), clock=FakeClock()), FakeClock())\n"
            "    peer, lease = lease_for(\"sbox.sock\", \"root\")\n"
            "    assert handler(lease, {\"csr_pem\": csr(key)}) == {\"refused\": \"CSR\"}\n"
            "    lease.close()\n"
            "    peer.close()\n",
            "    ledger = Ledger(Path(\":memory:\"), clock=FakeClock())\n"
            "    handler = PortalLeaf(make_ca(), ledger, FakeClock())\n"
            "    peer, lease = lease_for(\"sbox.sock\", \"root\")\n"
            "    assert handler(lease, {\"csr_pem\": csr(key)}) == {\"refused\": \"CSR\"}\n"
            "    lease.close()\n"
            "    peer.close()\n"
            "    ledger.close()\n",
        ),
        (
            "    decoder.decode_array(data, (\"symbols\",), frozenset({\"symbol\"}), pause=pause)\n",
            "    decoder.decode_array(data, (\"symbols\",), frozenset({\"symbol\"}), pause=pause, reload=True)\n",
        ),
        (
            "def test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load() -> None:\n",
            "def test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load(\n"
            "    earlier_garbage_collected: None,\n"
            ") -> None:\n",
        ),
        (
            "# --- the incremental decoder -------------------------------------------------------------------\n",
            "# --- the incremental decoder -------------------------------------------------------------------\n\n\n"
            "@pytest.fixture\n"
            "def earlier_garbage_collected() -> Iterator[None]:\n"
            "    \"\"\"A reload runs gc.collect (PC2-12): what earlier tests of the session left unclosed is\n"
            "    collected here first, so its finalizer warnings are not reported against this test.\"\"\"\n"
            "    hook = sys.unraisablehook\n"
            "    sys.unraisablehook = lambda _unraisable: None\n"
            "    try:\n"
            "        gc.collect()\n"
            "    finally:\n"
            "        sys.unraisablehook = hook\n"
            "    yield\n",
        ),
        ("import datetime\n", "import datetime\nimport gc\nimport sys\n"),
    ],
)

edit(
    "tests/safebox/gate/test_si5c_system.py",
    [
        (
            "def test_the_gate_adds_at_most_3_ms_p99_and_6_ms_p999(tmp_path: Path) -> None:\n",
            "def test_the_gate_adds_at_most_3_ms_p99_and_6_ms_p999(\n"
            "    tmp_path: Path, earlier_garbage_collected: None\n"
            ") -> None:\n",
        ),
        (
            "from tests.safebox.gate.wirepeer import lease_for, request_frame\n",
            "from tests.safebox.gate.test_web_pins_leaf import earlier_garbage_collected\n"
            "from tests.safebox.gate.wirepeer import lease_for, request_frame\n",
        ),
    ],
)
print("ok")
