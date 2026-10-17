from pathlib import Path
p = Path("src/trader_domain/contract_family.py")
t = p.read_text(encoding="utf-8")
subs = [
('''    label: str
    contract_size: bool''', '''    label: str
    """The start of a sentence about such a contract: "a USD-M", "an OKX swap"."""
    contract_size: bool'''),
('''        ContractVenue.USD_M: _SegmentSizes("USD-M", contract_size=False, contract_value=False),
        ContractVenue.COIN_M: _SegmentSizes("COIN-M", contract_size=True, contract_value=False),
        ContractVenue.BYBIT_LINEAR: _SegmentSizes(
            "Bybit linear", contract_size=False, contract_value=False
        ),
        ContractVenue.OKX_SWAP: _SegmentSizes("OKX swap", contract_size=False, contract_value=True),''',
'''        ContractVenue.USD_M: _SegmentSizes("a USD-M", contract_size=False, contract_value=False),
        ContractVenue.COIN_M: _SegmentSizes("a COIN-M", contract_size=True, contract_value=False),
        ContractVenue.BYBIT_LINEAR: _SegmentSizes(
            "a Bybit linear", contract_size=False, contract_value=False
        ),
        ContractVenue.OKX_SWAP: _SegmentSizes(
            "an OKX swap", contract_size=False, contract_value=True
        ),'''),
('''            return f"a {sizes.label} contract needs its {name}"''', '''            return f"{sizes.label} contract needs its {name}"'''),
('''            return f"a {sizes.label} contract has no {name}"''', '''            return f"{sizes.label} contract has no {name}"'''),
]
for old, new in subs:
    assert t.count(old) == 1, old[:50]
    t = t.replace(old, new)
p.write_text(t, encoding="utf-8", newline="\n")
