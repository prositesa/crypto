@pytest.mark.parametrize("segment", ["BYBIT_LINEAR", OKX_SWAP, OKX_BUSINESS])
def test_actual_logon_signs_once_with_same_key_and_retains_exact_sent_values(
    certs: Certs,
    relay: Relay,
    segment: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = spec_of(segment)
    key = bybit_key() if spec.venue is Venue.BYBIT else okx_key()
    calls: list[tuple[bytes, bool]] = []
    original = HmacSigningKey.sign

    def sign(owner: HmacSigningKey, message: bytes, *, sha512: bool = False) -> bytes:
        assert owner is key
        calls.append((message, sha512))
        return original(owner, message, sha512=sha512)

    monkeypatch.setattr(HmacSigningKey, "sign", sign)
    ws = WsFake(certs, spec.venue)
    collected = Collected(relay.attach(spec.venue))
    target = session(certs, spec, ws, relay, source=StaticKeys({spec.venue: key}))
    stop, thread = running(target)
    try:
        assert ws.subscribed.wait(10)
        assert wait_until(lambda: collected.has(None))
        assert len(calls) == 1
        assert calls[0][1] is False
        auth = json.loads(ws.received[0])
        secrets: tuple[str, ...]
        if spec.venue is Venue.BYBIT:
            api_key, expires, signature = auth["args"]
            assert calls[0][0] == ("GET/realtime" + str(expires)).encode("ascii")
            secrets = (api_key, signature)
        else:
            fields = auth["args"][0]
            assert calls[0][0] == (fields["timestamp"] + "GET/users/self/verify").encode("ascii")
            secrets = (fields["apiKey"], fields["passphrase"], fields["sign"])
        assert all(type(value) is str and value for value in secrets)
        assert all(
            PrivateSession._has_secret(json.dumps({"note": value}), None, secrets)
            for value in secrets
        )
        assert [json.loads(frame)["op"] for frame in ws.received[:2]] == [
            "auth" if spec.venue is Venue.BYBIT else "login",
            "subscribe",
        ]
        assert all(outbound_allowed(spec.venue, frame, segment=segment) for frame in ws.received)
    finally:
        stop.set()
        thread.join(10)
        ws.stop()
    assert not thread.is_alive()


@pytest.mark.parametrize("venue", [Venue.BYBIT, Venue.OKX])
def test_public_auth_builder_bytes_match_single_signed_internal_frame(
    venue: Venue,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = bybit_key() if venue is Venue.BYBIT else okx_key()
    calls: list[bytes] = []
    original = HmacSigningKey.sign

    def sign(owner: HmacSigningKey, message: bytes, *, sha512: bool = False) -> bytes:
        assert owner is key
        calls.append(message)
        return original(owner, message, sha512=sha512)

    monkeypatch.setattr(HmacSigningKey, "sign", sign)
    if venue is Venue.BYBIT:
        frame, retained = websock._bybit_auth(key, expires_ms=123)
        assert len(calls) == 1
        api_key, expires, signature = json.loads(frame)["args"]
        assert retained == (api_key, signature)
        assert type(expires) is int
        assert bybit_auth(key, expires_ms=123) == frame
    else:
        frame, retained = websock._okx_login(key, timestamp_s=123)
        assert len(calls) == 1
        fields = json.loads(frame)["args"][0]
        assert retained == (fields["apiKey"], fields["passphrase"], fields["sign"])
        assert type(fields["timestamp"]) is str
        assert okx_login(key, timestamp_s=123) == frame
    assert len(calls) == 2
    assert calls[0] == calls[1]
