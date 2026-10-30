from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:80], s.count(old))
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


edit(
    "tests/safebox/gate/test_si5c_system.py",
    [
        (
            '    sbox_listener = Listener(\n'
            '        "sbox.sock", sbox_at, handler=serve_sbox(gate.pipeline, Relay(), CLOCK, verbs),\n'
            '        events=ledger, clock=CLOCK,\n'
            '    )  # fmt: skip\n',
            '    served = Watched(serve_sbox(gate.pipeline, Relay(), CLOCK, verbs))\n'
            '    sbox_listener = Listener(\n'
            '        "sbox.sock", sbox_at, handler=served, events=ledger, clock=CLOCK,\n'
            '    )  # fmt: skip\n',
        ),
        (
            "        refusals = sbox_listener.refusals._windows\n"
            "        assert refusals[os.getuid()][1] >= 2_000\n",
            "        # Not one flood connection was ever served: only core's six and the portal's halt.\n"
            '        assert sorted(served.roles) == ["core"] * 6 + ["portal"]\n'
            "        assert sbox_listener.refusals._windows[os.getuid()][1] > 0  # recorded at accept\n",
        ),
        (
            '@LINUX\n@pytest.mark.usefixtures("earlier_garbage_collected")\n'
            "def test_the_gate_adds_at_most_3_ms_p99_and_6_ms_p999(tmp_path: Path) -> None:\n"
            "    sys.setswitchinterval(0.001)\n"
            "    report = bench.run(tmp_path)\n"
            "    assert report.decoded_documents >= 3  # markPrice at 1 Hz plus both reloads in the window\n"
            "    assert report.p99_ms <= bench.P99_MS, report\n"
            "    assert report.p999_ms <= bench.P999_MS, report\n",
            "@LINUX\n"
            "def test_the_gate_adds_at_most_3_ms_p99_and_6_ms_p999() -> None:\n"
            '    """The plan\'s entry point in its own process (as sbox runs: its own heap and threads,\n'
            '    switch interval 0.001), never inside the test runner\'s process."""\n'
            "    done = subprocess.run(  # noqa: S603 - the fixed bench module, -I\n"
            '        [sys.executable, "-I", "-m", "trader_safebox.gate.bench"],\n'
            "        capture_output=True,\n"
            "        text=True,\n"
            "        cwd=ROOT,\n"
            "        timeout=600,\n"
            "        check=False,\n"
            "    )\n"
            "    words = dict(\n"
            '        item.split("=", 1) for item in done.stdout.split() if "=" in item\n'
            "    )\n"
            '    assert int(words["documents"]) >= 3, done.stdout  # 1 Hz markPrice and both reloads\n'
            '    assert float(words["p99_ms"]) <= bench.P99_MS, done.stdout\n'
            '    assert float(words["p999_ms"]) <= bench.P999_MS, done.stdout\n'
            "    assert done.returncode == 0, done.stdout + done.stderr\n",
        ),
        (
            "from tests.safebox.gate.test_web_pins_leaf import (  # noqa: F401 - a fixture, used by name\n"
            "    earlier_garbage_collected,\n"
            ")\n",
            "",
        ),
    ],
)
edit(
    "src/trader_safebox/gate/bench.py",
    [
        (
            "def main(argv: Sequence[str] | None = None) -> int:\n    del argv\n",
            "def main(argv: Sequence[str] | None = None) -> int:\n    del argv\n"
            "    sys.setswitchinterval(0.001)  # as sbx sets it (PC2-12)\n",
        ),
    ],
)
print("ok")
