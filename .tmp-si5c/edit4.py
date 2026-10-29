from pathlib import Path

p = Path("tests/safebox/gate/test_web_pins_leaf.py")
s = p.read_text(encoding="utf-8")
pairs = [
    (
        '''    assert decoder.decode_array(nested, ("result", "list"), frozenset({"q"})) == [
        {"q": decoder.Decimal("1.5")} if False else {"q": "1.5"}
    ]''',
        '''    assert decoder.decode_array(nested, ("result", "list"), frozenset({"q"})) == [{"q": "1.5"}]''',
    ),
    (
        '''    with pytest.raises(Exception):  # noqa: B017, PT011 - SF-1's verifier refuses the copy
        peerauth.pin_offers(trust, [tmp_path / "bad"], record=ledger.record, security_event=events.append)''',
        '''    with pytest.raises(fsio.FsioRefusedError):  # SF-1's verifier refuses the copy
        peerauth.pin_offers(
            trust, [tmp_path / "bad"], record=ledger.record, security_event=events.append
        )''',
    ),
    (
        "from trader_safebox.gate import bench, decoder, peerauth\n",
        "from trader_safebox import fsio\nfrom trader_safebox.gate import bench, decoder, peerauth\n",
    ),
]
for old, new in pairs:
    assert s.count(old) == 1, old[:50]
    s = s.replace(old, new)
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
