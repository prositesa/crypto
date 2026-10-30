from pathlib import Path

p = Path("tests/safebox/gate/test_si5c_system.py")
s = p.read_text(encoding="utf-8")
pairs = [
    (
        '''        placed = dispatcher.send(Venue.BINANCE, stop, sign_basis_ms=clock.now_utc_ns() // 1_000_000, protect=True)
        assert getattr(placed, "status", None) == 200, placed
        assert all(seen.path != "/fapi/v1/order" or True for seen in server.requests())
        assert not any(seen for seen in server.requests() if False)
        statuses = [venue_row for venue_row in venue.log]
        assert all(getattr(row, "status", 200) != 429 for row in statuses)  # no 429 was seen
''',
        '''        basis = clock.now_utc_ns() // 1_000_000
        placed = dispatcher.send(Venue.BINANCE, stop, sign_basis_ms=basis, protect=True)
        assert getattr(placed, "status", None) == 200, placed  # B1 still places gps
        assert [seen.path for seen in server.requests()] == ["/fapi/v1/algoOrder"]
        assert 429 not in statuses  # no 429 was seen
''',
    ),
    (
        '''    server = HttpsFake(certs, binance_model(venue))
    server.delay_s = 0.005  # the injected 5 ms round trip''',
        '''    model = binance_model(venue)
    statuses: list[int] = []

    def answer(seen: Seen) -> tuple[int, list[tuple[str, str]], bytes]:
        found = model(seen)
        statuses.append(found[0])
        return found

    server = HttpsFake(certs, answer)
    server.delay_s = 0.005  # the injected 5 ms round trip''',
    ),
    (
        '''

def test_unused_names_stay_referenced() -> None:
    assert (json, parse_qsl, Lane, Iterator, write_frame, Devices) is not None
''',
        "\n",
    ),
    ("import json\n", ""),
    ("from collections.abc import Callable, Iterator\n", "from collections.abc import Callable\n"),
    ("from urllib.parse import parse_qsl\n", ""),
    ("from tests.safebox.gate.wirepeer import request_frame, write_frame\n", "from tests.safebox.gate.wirepeer import lease_for, request_frame\n"),
    ("from trader_safebox.guard.rules import Lane\n", ""),
    ("        from tests.safebox.gate.wirepeer import lease_for\n\n", ""),
]
for old, new in pairs:
    assert s.count(old) == 1, old[:60]
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
