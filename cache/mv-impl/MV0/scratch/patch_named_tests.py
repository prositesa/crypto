"""Scratch patch: the named test lines of MV0 iterate BINANCE_SEGMENTS; the member pin is four."""

from pathlib import Path


def patch(path: str, subs: list[tuple[str, str, int]]) -> None:
    file = Path(path)
    text = file.read_text(encoding="utf-8")
    for old, new, count in subs:
        assert text.count(old) == count, (path, old[:60], text.count(old))
        text = text.replace(old, new)
    file.write_text(text, encoding="utf-8", newline="\n")


patch(
    "tests/unit/binance_market/test_market_endpoints.py",
    [
        (
            "from trader_domain.contract_family import ContractVenue\n",
            "from trader_domain.contract_family import ContractVenue\n"
            "from trader_domain.venues import BINANCE_SEGMENTS\n",
            1,
        ),
        # lines 89, 121, 127 and 134: the Binance-only endpoints are asked for the Binance segments
        ("    for venue in ContractVenue:\n", "    for venue in BINANCE_SEGMENTS:\n", 4),
    ],
)
patch(
    "tests/unit/binance_market/test_market_client_loopback.py",
    [
        (
            "from trader_domain.contract_family import ContractVenue\n",
            "from trader_domain.contract_family import ContractVenue\n"
            "from trader_domain.venues import BINANCE_SEGMENTS\n",
            1,
        ),
        ("    for venue in ContractVenue:\n", "    for venue in BINANCE_SEGMENTS:\n", 1),
    ],
)
patch(
    "tests/unit/domain/test_contract_family.py",
    [
        (
            '    assert [member.name for member in ContractVenue] == ["USD_M", "COIN_M"]\n',
            "    # the listing segments: the two Binance hosts, then (multi-venue task MV0, appended)\n"
            "    # Bybit linear and OKX swap\n"
            "    assert [member.name for member in ContractVenue] == [\n"
            '        "USD_M",\n'
            '        "COIN_M",\n'
            '        "BYBIT_LINEAR",\n'
            '        "OKX_SWAP",\n'
            "    ]\n",
            1,
        ),
    ],
)
print("patched")
