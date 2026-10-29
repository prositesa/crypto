from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) >= 1, (path, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


edit(
    "tests/safebox/gate/test_web_pins_leaf.py",
    [
        ("decoder.time.perf_counter_ns()", "perf_counter_ns()"),
        ("import threading\n", "import threading\nfrom time import perf_counter_ns\n"),
    ],
)
s = Path("tests/safebox/gate/test_si5c_system.py").read_text(encoding="utf-8")
i = s.index("wait_until(lambda u=uid:")
j = s.index("\n", i)
line = s[i:j]
print(line)
edit(
    "tests/safebox/gate/test_si5c_system.py",
    [
        (line, "wait_until(_refused(listener, uid))"),
        (
            'sorted(fields["actor"] for _, fields in ledger.rows(LedgerKind.HALT))',
            'sorted(str(fields["actor"]) for _, fields in ledger.rows(LedgerKind.HALT))',
        ),
        (
            "@LINUX\n@pytest.mark.parametrize(\"name\"",
            "def _refused(listener: Listener, uid: int) -> Callable[[], bool]:\n"
            "    return lambda: uid in listener.refusals._windows\n\n\n"
            "@LINUX\n@pytest.mark.parametrize(\"name\"",
        ),
    ],
)
print("ok")
