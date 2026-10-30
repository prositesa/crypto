from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text()
    for a, b in pairs:
        assert s.count(a) == 1, (path, a[:70])
        s = s.replace(a, b, 1)
    p.write_text(s)


edit(
    "tests/architecture/rules/scope.py",
    [
        (
            '''        "Exact Bus definition; cursor acknowledgement after consumer success only, "
        "no exchange input replay, process startup or trading authority.",
    ),
''',
            '''        "Exact Bus definition; cursor acknowledgement after consumer success only, "
        "no exchange input replay, process startup or trading authority.",
    ),
    Grant(
        "src/trader/bus/timers.py",
        "SCOPE-LATER",
        "class Timers",
        _PHASE_5 + " E11; AR-E-01; the one monotonic deadline heap",
        "Exact Timers definition; injected monotonic clock only, no sleep, thread, event loop, "
        "process or trading authority.",
    ),
''',
        )
    ],
)

p = Path("tests/architecture/test_tripwires.py")
s = p.read_text()
for indent in ("    ", "        "):
    old = f'{indent}("src/trader/bus/outbox.py", "SCOPE-LATER", "class Bus"),\n'
    assert s.count(old) == 1, indent
    s = s.replace(
        old, old + f'{indent}("src/trader/bus/timers.py", "SCOPE-LATER", "class Timers"),\n', 1
    )
for a, b in [
    (
        '    grants = tuple(grant for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-LATER")\n'
        "    assert len(grants) == 6\n",
        '    grants = tuple(grant for grant in PHASE_5_GRANTS if grant.rule == "SCOPE-LATER")\n'
        "    assert len(grants) == 7\n",
    ),
    (
        '        ("Bus", "src/trader/bus/outbox.py"),\n        ("ExecEngine",',
        '        ("Bus", "src/trader/bus/outbox.py"),\n'
        '        ("Timers", "src/trader/bus/timers.py"),\n        ("ExecEngine",',
    ),
]:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b, 1)
p.write_text(s)
print("ok")
