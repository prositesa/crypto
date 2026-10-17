"""E5: close storms. Rounds of 8 sessions that the server closes right after the upgrade (Close
1000/1001/1008, FIN, abort) while the client has not called receive/close yet; then a 9th connect.
Does the transport's bookkeeping (session ceiling 8) recover, does anything stay open?"""

import asyncio
import sys

from common import ScriptedWsServer, StreamRefusedError, drain_warnings, loopback, run

KINDS = ("close1000", "close1001", "close1008", "fin", "abort")


async def storm(rounds: int, kind: str, read_after: bool) -> str:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        refused = 0
        for _ in range(rounds):
            sessions = []
            for _ in range(8):
                try:
                    sessions.append(await kit.connect())
                except StreamRefusedError:
                    refused += 1
            peers = [p for p in server.peers if not p.finished.is_set()]
            for peer in peers:
                if kind.startswith("close"):
                    await peer.close(int(kind[5:]))
                elif kind == "fin":
                    peer.fin()
                else:
                    peer.abort()
            await asyncio.sleep(0.05)
            if read_after:
                for session in sessions:
                    try:
                        async with asyncio.timeout(2):
                            await session.receive()
                    except BaseException:  # noqa: BLE001
                        pass
        live = kit.transport.live_session_count
        tracked = len(kit.transport._sessions)
        try:
            ninth = await kit.connect()
            ninth_outcome = "connected"
            await ninth.close()
        except StreamRefusedError as exc:
            ninth_outcome = f"REFUSED {exc.rule}"
        await asyncio.sleep(0.3)
        return (
            f"{kind:9s} read_after={read_after!s:5s} rounds={rounds} refused_during={refused} "
            f"live_count={live} tracked={tracked} next_connect={ninth_outcome} server_open={server.open_connections}"
        )


def main() -> int:
    for kind in KINDS:
        for read_after in (False, True):
            print(run(storm(10, kind, read_after)), drain_warnings()[:2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
