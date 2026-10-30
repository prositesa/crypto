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
            '''def quiet_gc(*, reload: bool) -> Iterator[None]:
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
            gc.enable()
''',
            '''def quiet_gc(*, reload: bool) -> Iterator[None]:
    """No collection runs while a document is decoded (gc.disable). A table RELOAD (exchangeInfo,
    brackets, risk limits, tiers, instruments) also runs gc.collect before it and gc.freeze
    (PC2-12); the 1 Hz arrays (markPrice) are not reloads and never collect.

    What a reload freezes stays frozen: the collector never scans it again, so no later
    collection holds the GIL over the long-lived tables (``settle_heap`` does the same once after
    sbox's composition). The cost: a reference cycle among objects alive at a reload is not
    reclaimed by the cyclic collector; reference counting still frees everything else."""
    was_enabled = gc.isenabled()
    if reload:
        gc.collect()
        gc.freeze()
    gc.disable()
    try:
        yield
    finally:
        if was_enabled:
            gc.enable()


def settle_heap() -> None:
    """Once, after sbox's composition: collect, then freeze the long-lived heap (PC2-12)."""
    gc.collect()
    gc.freeze()
''',
        ),
    ],
)
edit(
    "src/trader_safebox/gate/bench.py",
    [
        ("from trader_safebox.gate.decoder import decode_array\n", "from trader_safebox.gate.decoder import decode_array, settle_heap\n"),
        ("        with _Load(directory / \"sbox.db\") as load:\n", "        settle_heap()  # as sbx does once its composition is done\n        with _Load(directory / \"sbox.db\") as load:\n"),
    ],
)
edit(
    "src/trader_safebox/sbx.py",
    [
        ("    io.start()\n", "    io.start()\n    settle_heap()  # the long-lived heap is never scanned again (PC2-12)\n"),
        ("from trader_safebox.gate.clock import ExchangeClocks\n", "from trader_safebox.gate.clock import ExchangeClocks\nfrom trader_safebox.gate.decoder import settle_heap\n"),
    ],
)
edit(
    "tests/safebox/gate/test_si5c_system.py",
    [
        ("        capture_output=True,\n        text=True,\n        cwd=ROOT,\n        timeout=600,\n", "        capture_output=True,\n        text=True,\n        encoding=\"utf-8\",\n        cwd=ROOT,\n        timeout=600,\n"),
    ],
)
print("ok")
