from pathlib import Path

p = Path("tests/contract/stream/test_ws_transport.py")
s = p.read_text(encoding="utf-8")
marker = "def test_a_redirect_is_never_followed() -> None:"
assert s.count(marker) == 1
addition = '''@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (300, StreamFaultReason.REDIRECT_REFUSED),
        (301, StreamFaultReason.REDIRECT_REFUSED),
        (399, StreamFaultReason.REDIRECT_REFUSED),
        (400, StreamFaultReason.HTTP_STATUS),
        (403, StreamFaultReason.HTTP_STATUS),
        (500, StreamFaultReason.HTTP_STATUS),
    ],
)
def test_the_redirect_range_is_exactly_300_to_399(status: int, reason: StreamFaultReason) -> None:
    """Mutants W37 and W38 of the A mutation sweep: 300 and 399 are redirects, 400 is not."""

    async def scenario() -> None:
        async with loopback(ScriptedWsServer(script=refusal(status))) as kit:
            fault = await fault_of_connect(kit)
            assert (fault.reason, fault.http_status) == (reason, status)

    run(scenario())


'''
s = s.replace(marker, addition + marker, 1)
p.write_text(s, encoding="utf-8", newline="\n")
