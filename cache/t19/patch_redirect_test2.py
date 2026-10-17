from pathlib import Path

p = Path("tests/contract/stream/test_ws_transport.py")
s = p.read_text(encoding="utf-8")
old = '''    async def scenario() -> None:
        async with loopback(ScriptedWsServer(script=refusal(status))) as kit:
            fault = await fault_of_connect(kit)
            assert (fault.reason, fault.http_status) == (reason, status)

    run(scenario())
'''
new = '''    def answer(connection: Any, request: Any) -> Response:
        """Any status number, valid for the library or not (399 is no ``HTTPStatus``)."""
        del connection, request
        headers = Headers([("Content-Length", "2"), ("Content-Type", "text/plain")])
        return Response(status, "Test", headers, b"x\n")

    async def scenario() -> None:
        async with loopback(ScriptedWsServer(script=answer)) as kit:
            fault = await fault_of_connect(kit)
            assert (fault.reason, fault.http_status) == (reason, status)

    run(scenario())
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)
old = "import pytest\nfrom pydantic import ValidationError\n"
new = "import pytest\nfrom pydantic import ValidationError\nfrom websockets.datastructures import Headers\nfrom websockets.http11 import Response\n"
assert s.count(old) == 1
s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8", newline="\n")
