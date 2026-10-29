from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) >= 1, (path, old[:80])
        s = s.replace(old, new)
    p.write_text(s, encoding="utf-8", newline="\n")


edit(
    "tests/safebox/gate/test_si5c_system.py",
    [
        (
            'def address() -> str:\n    return "\\0si5-peer-" + os.urandom(8).hex()\n',
            'def address() -> str:\n    return "\\0si5-peer-" + uuid.uuid4().hex  # the uid fixture\'s target form\n',
        ),
        ("import tomllib\n", "import tomllib\nimport uuid\n"),
        ("from collections.abc import Callable\n", "from collections.abc import Callable, Mapping\nfrom urllib.parse import urlencode\n"),
        (
            "    try:\n        assert child.stdout is not None\n",
            "    assert child.stdout is not None\n    try:\n",
        ),
        (
            "        if child.poll() is None:\n            child.kill()\n            child.wait(10)\n",
            "        if child.poll() is None:\n            child.kill()\n            child.wait(10)\n"
            "        child.stdout.close()\n",
        ),
        # Kraken: its rows stay disabled until KR15; the allow-list is stood in for (as SI5-a's
        # Kraken gate test does) so the clock row and the sender are what runs.
        (
            "def test_kraken_reducing_requests_are_signed_at_once_during_a_1015(  # noqa: PLR0915\n"
            "    tmp_path: Path, certs: Certs\n"
            ") -> None:\n",
            "def kraken_canonical(params: Mapping[str, str], row: str = \"KR-W1\") -> venues.CanonicalRequest:\n"
            "    return venues.CanonicalRequest(\n"
            "        method=\"POST\",\n"
            "        host=\"futures.kraken.com\",\n"
            "        path=\"/derivatives/api/v3/sendorder\",\n"
            "        query=\"\",\n"
            "        body=urlencode(sorted(params.items())).encode(),\n"
            "        nonsecret_headers=((\"Content-Type\", \"application/x-www-form-urlencoded\"),),\n"
            "        row_id=row,\n"
            "        segment=\"KRAKEN_PF\",\n"
            "        kind=venues.Kind.WRITE,\n"
            "        pool=\"KRAKEN\",\n"
            "        weight=10,\n"
            "    )\n\n\n"
            "def kraken_build(\n"
            "    venue: Venue, segment: str, endpoint_id: str, params: Mapping[str, str], *, minter: object\n"
            ") -> venues.CanonicalRequest:\n"
            "    del venue, segment, minter\n"
            "    return kraken_canonical(params, endpoint_id)\n\n\n"
            "def test_kraken_reducing_requests_are_signed_at_once_during_a_1015(  # noqa: PLR0915\n"
            "    tmp_path: Path, certs: Certs, monkeypatch: pytest.MonkeyPatch\n"
            ") -> None:\n"
            "    monkeypatch.setattr(venues, \"build\", kraken_build)\n",
        ),
        (
            "        clock=clock,\n        spawn=lambda work: work(),\n    )\n    clocks = ExchangeClocks(clock, probe)\n",
            "        clock=clock,\n    )\n    clocks = ExchangeClocks(clock, probe)\n",
        ),
        (
            "        assert any(p.startswith(\"/derivatives/api/v3/tickers\") for p in paths)  # the 1015 probe\n"
            "        stp = venues.build(\n"
            "            Venue.KRAKEN, \"KRAKEN_PF\", \"KR-W1\",\n"
            "            {\"orderType\": \"stp\", \"symbol\": \"PF_XBTUSD\", \"side\": \"sell\", \"size\": \"1\",\n"
            "             \"cliOrdId\": own_id(\"gps\", 2), \"stopPrice\": \"50000\", \"triggerSignal\": \"mark\",\n"
            "             \"reduceOnly\": \"true\"},\n"
            "            minter=venues.Minter.GUARD,\n"
            "        )  # fmt: skip\n",
            "        probed = wait_until(lambda: any(p.startswith(\"/derivatives/api/v3/tickers\") for p in paths))\n"
            "        assert probed  # the keyless read was tried and met the 1015\n"
            "        assert wait_until(lambda: clocks._venues[Venue.KRAKEN].quiet_until_ns is not None)  # noqa: SLF001\n"
            "        stp = kraken_canonical(\n"
            "            {\"orderType\": \"stp\", \"symbol\": \"PF_XBTUSD\", \"side\": \"sell\", \"size\": \"1\",\n"
            "             \"cliOrdId\": own_id(\"gps\", 2), \"stopPrice\": \"50000\", \"triggerSignal\": \"mark\",\n"
            "             \"reduceOnly\": \"true\"}\n"
            "        )  # fmt: skip  # B1's stp (role gps, minted by sbox's guard)\n",
        ),
    ],
)
edit(
    "tests/safebox/gate/test_web_pins_leaf.py",
    [
        (
            '    for role in ("portal", "core", "deploy"):\n'
            '        peer, lease = lease_for("sbox.sock", role)\n'
            "        with pytest.raises(AdmissionError):\n"
            '            lease.require_verb("tls.portal_leaf")\n'
            "        peer.close()\n",
            '    for role in ("portal", "core", "deploy"):\n'
            '        peer, lease = lease_for("sbox.sock", role)\n'
            "        with pytest.raises(AdmissionError):\n"
            '            lease.require_verb("tls.portal_leaf")\n'
            "        lease.close()\n"
            "        peer.close()\n",
        ),
        (
            "    assert held, \"the decoder never yielded\"\n"
            "    assert max(held) < 5_000_000  # each GIL hold is bounded (PC2-12), far below a json.loads\n",
            "    assert len(held) > 10, \"the decoder never yielded\"\n"
            "    # The first interval holds the plan's gc.collect before a reload; every later one is\n"
            "    # pure decoding between two yields: each GIL hold stays bounded (PC2-12).\n"
            "    assert max(held[1:]) < 5_000_000\n",
        ),
    ],
)
print("ok")
