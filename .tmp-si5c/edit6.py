from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) >= 1, (path, old[:70])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


edit(
    "tests/safebox/gate/killchild.py",
    [('            "selfTradePreventionMode": "EXPIRE_MAKER",\n        },  # fmt: skip\n',
      '            "selfTradePreventionMode": "EXPIRE_MAKER",\n        },\n')],
)
edit(
    "tests/safebox/gate/test_si5c_system.py",
    [
        ("    return lambda lease: None\n", "    return lambda _lease: None\n"),
        (
            "def test_halt_and_venue_stop_work_while_2000_connections_arrive(tmp_path: Path) -> None:",
            "def test_halt_and_venue_stop_work_while_2000_connections_arrive(  # noqa: PLR0915\n    tmp_path: Path,\n) -> None:",
        ),
        ('len(os.listdir("/proc/self/fd"))', 'len(list(Path("/proc/self/fd").iterdir()))'),
        (
            """        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for host in HOST_TEXT.findall(node.value):
                    if host not in allowed:
                        foreign.append((path.name, host))""",
            """        literals = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        ]
        foreign.extend(
            (path.name, host)
            for text in literals
            for host in HOST_TEXT.findall(text)
            if host not in allowed
        )""",
        ),
        ("        started = time.monotonic()\n", "        started = CLOCK.monotonic_ns()\n"),
        (
            "        assert time.monotonic() - started < 1.5  # one round trip, no 2,000 ms hold\n",
            "        assert CLOCK.monotonic_ns() - started < 1_500_000_000  # no 2,000 ms hold\n",
        ),
        (
            "        assert time.monotonic() - started < 1.5\n",
            "        assert CLOCK.monotonic_ns() - started < 1_500_000_000\n",
        ),
        (
            """        answer = accounts(lease, {"request_id": "A1", "venue": "KRAKEN", "segment": "KRAKEN_PF",
                                  "path": "/derivatives/api/v3/accounts", "params": {}})  # fmt: skip
        assert answer is not None and answer["outcome"] == "SENT", answer""",
            """        read = {
            "request_id": "A1", "venue": "KRAKEN", "segment": "KRAKEN_PF",
            "path": "/derivatives/api/v3/accounts", "params": {},
        }  # fmt: skip
        answer = accounts(lease, read)
        assert answer is not None
        assert answer["outcome"] == "SENT", answer""",
        ),
    ],
)
edit(
    "tests/safebox/gate/test_verbs.py",
    [
        (
            '        assert answer is not None and answer["kind"] == "UNKNOWN"  # another boot: never NEVER_SENT\n',
            '        assert answer is not None\n        assert answer["kind"] == "UNKNOWN"  # another boot: never NEVER_SENT\n',
        ),
        (
            '    assert answer is not None and answer["result"] == "MOVED", answer\n',
            '    assert answer is not None\n    assert answer["result"] == "MOVED", answer\n',
        ),
    ],
)
print("ok")
