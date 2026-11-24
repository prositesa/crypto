"""The SI8 load test under the MX-2 caps (task SI8; PC2-05, E32).

Owner document: .cache/si-design/PLAN.md task SI8: "with 16 idle TLS keep-alive connections open
from 192.168.0.100, plus 4 TCP connects that never send a ClientHello, plus a key.check in
flight, a STOP LIVE POST, a GO LIVE POST and a /pair/status poll all succeed within 2 s, and
sbweb's VmData stays under its cap"; 4.1 MX-2 (sbweb RLIMIT_DATA 64 MiB, MALLOC_ARENA_MAX=2).

sbweb runs as its own process through its real entry (``main``) on a listening socket the test
binds and passes by fd, exactly as the root supervisor passes fd 4, under RLIMIT_DATA 64 MiB and
MALLOC_ARENA_MAX=2. Its web.sock is a recording stand-in for sbox on a Unix socket, which holds
key.check in flight for the whole test. Loopback 127.0.0.1 stands in for 192.168.0.100 (the
test has no such route); the allow-list is passed to the entry the way the supervisor would.
The container legs (only root can bind 844; no other uid takes the port while sbweb is down) are
the router container's (SI9 acceptance) and are not run here.
"""

import json
import os
import socket
import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.safebox.approve.support import (
    GOOD,
    INSIDE,
    PRE,
    Reply,
    Tls,
    args_body,
    connection,
    fetch,
    make_tls,
    meta_csrf,
    post_headers,
    seconds,
    send,
)
from trader_safebox.approve import web

DATA_CAP = 64 * 1024 * 1024
"""MX-2: sbweb RLIMIT_DATA 64 MiB."""
WINDOW_S = 2.0
SRC = Path(web.__file__).resolve().parents[2]
ENTRY = (
    "import resource, sys\n"
    "cap = int(sys.argv[1])\n"
    "resource.setrlimit(resource.RLIMIT_DATA, (cap, cap))\n"
    "sys.path.insert(0, sys.argv[2])\n"
    "from trader_safebox.approve.web import main\n"
    "sys.exit(main(sys.argv[3:]))\n"
)


class StandIn:
    """web.sock for the load test: answers at once, except key.check, held until the end."""

    def __init__(self, path: Path) -> None:
        self.verbs: list[str] = []
        self.key_check = threading.Event()
        self.release = threading.Event()
        self._listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._listener.bind(str(path))
        self._listener.listen(64)
        self._threads: list[threading.Thread] = []
        self._accepting = threading.Thread(target=self._accept, daemon=True)
        self._accepting.start()

    def _accept(self) -> None:
        while True:
            try:
                peer, _ = self._listener.accept()
            except OSError:
                return
            thread = threading.Thread(target=self._serve, args=(peer,), daemon=True)
            self._threads.append(thread)
            thread.start()

    def _serve(self, peer: socket.socket) -> None:
        with peer:
            peer.settimeout(30)
            try:
                size = int.from_bytes(self._exact(peer, 4), "big")
                outer = json.loads(self._exact(peer, size))
            except (OSError, ValueError):
                return
            verb = str(outer["verb"])
            self.verbs.append(verb)
            if verb == "key.check":
                self.key_check.set()
                self.release.wait(30)
                return
            answers: dict[str, dict[str, object]] = {
                "halt": {"halted": True},
                "golive": {"halt": False, "live_on": True},
                "pair.status": {"display_id": "ABC-DEF", "state": "PENDING"},
            }
            args = outer["payload"]["args"]
            answer = answers.get(verb, {"available": False, "section": args.get("section", "")})
            if verb == "view" and args.get("section") == "header":
                answer = {"available": True, "phrase": "load test", "section": "header"}
            body = json.dumps({"payload": answer, "v": 1, "verb": verb}).encode("ascii")
            try:
                peer.sendall(len(body).to_bytes(4, "big") + body)
            except OSError:
                return

    @staticmethod
    def _exact(peer: socket.socket, count: int) -> bytes:
        data = b""
        while len(data) < count:
            part = peer.recv(count - len(data))
            if not part:
                raise OSError("closed")
            data += part
        return data

    def close(self) -> None:
        """End every thread of the stand-in: shutdown wakes the accept blocked on the listener
        (EINVAL), which close alone does not on Linux, so the accept thread would outlive the
        test and every later thread count in the same process."""
        self.release.set()
        self._listener.shutdown(socket.SHUT_RDWR)
        self._listener.close()
        self._accepting.join(10)
        assert not self._accepting.is_alive(), "the stand-in's accept thread did not end"
        for thread in self._threads:
            thread.join(10)


@contextmanager
def sbweb(tmp_path: Path, tls: Tls) -> Iterator[tuple[int, subprocess.Popen[bytes], StandIn]]:
    stand_in = StandIn(tmp_path / "w.sock")
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind((INSIDE, 0))
    listener.listen(64)
    port = int(listener.getsockname()[1])
    fd = listener.fileno()
    argv = [
        "--fd", str(fd), "--cert", str(tls.cert), "--key", str(tls.key),
        "--web-sock", str(tmp_path / "w.sock"), "--sources", INSIDE,
    ]  # fmt: skip
    with (tmp_path / "sbweb.err").open("wb") as errors:
        child = subprocess.Popen(
            [sys.executable, "-I", "-c", ENTRY, str(DATA_CAP), str(SRC), *argv],
            pass_fds=(fd,),
            env={"MALLOC_ARENA_MAX": "2", "PATH": os.environ.get("PATH", "")},
            stdout=subprocess.DEVNULL,
            stderr=errors,
        )
    listener.close()
    try:
        yield port, child, stand_in
    finally:
        child.terminate()
        try:
            child.wait(10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(10)
        stand_in.close()


def wait_ready(port: int, tls: Tls, errors: Path) -> None:
    deadline = seconds() + 20
    while seconds() < deadline:
        try:
            if fetch(port, tls, "GET", "/static/app.css").status == 200:
                return
        except OSError:
            threading.Event().wait(0.1)
    pytest.fail("sbweb did not start: " + errors.read_text(encoding="utf-8", errors="replace"))


def vm_data_bytes(pid: int) -> int:
    for line in Path(f"/proc/{pid}/status").read_text(encoding="utf-8").splitlines():
        if line.startswith("VmData:"):
            return int(line.split()[1]) * 1024
    raise AssertionError("no VmData line")


def test_stop_go_live_and_pair_status_pass_within_2_s_under_load_and_the_cap(
    tmp_path: Path,
) -> None:
    tls = make_tls(tmp_path)
    with sbweb(tmp_path, tls) as (port, child, stand_in):
        wait_ready(port, tls, tmp_path / "sbweb.err")
        jar = f"{web.DEVICE_COOKIE}={GOOD}; {web.PRE_COOKIE}={PRE}"
        page = fetch(port, tls, "GET", "/", headers={"Cookie": jar})
        assert page.status == 200
        csrf = meta_csrf(page.text)
        press = post_headers(cookie=jar, csrf=csrf)
        idle = [connection(port, tls) for _ in range(web.MAX_CONNECTIONS)]
        silent: list[socket.socket] = []
        checking: threading.Thread | None = None
        results: dict[str, Reply | BaseException] = {}

        def run(name: str, method: str, path: str, body: bytes | None) -> None:
            try:
                headers = press if method == "POST" else {"Cookie": jar}
                results[name] = fetch(port, tls, method, path, headers=headers, body=body)
            except OSError as error:
                results[name] = error

        try:
            for conn in idle:
                assert send(conn, "GET", "/static/app.css").status == 200  # kept alive
            silent = [socket.create_connection((INSIDE, port), timeout=5) for _ in range(4)]
            checking = threading.Thread(
                target=run, args=("key.check", "POST", "/act/key.check", args_body({"v": "OKX"}))
            )
            checking.start()
            assert stand_in.key_check.wait(5), "key.check is in flight"
            presses = [
                threading.Thread(target=run, args=(name, method, path, body))
                for name, method, path, body in (
                    ("halt", "POST", "/act/halt", args_body({})),
                    ("golive", "POST", "/act/golive", args_body({})),
                    ("pair.status", "GET", "/pair/status", None),
                )
            ]
            began = seconds()
            for thread in presses:
                thread.start()
            for thread in presses:
                thread.join(WINDOW_S + 5)
            elapsed = seconds() - began
            assert elapsed < WINDOW_S, elapsed
            outcomes = {name: results.get(name) for name in ("halt", "golive", "pair.status")}
            assert all(isinstance(found, Reply) for found in outcomes.values()), outcomes
            assert [found.json() for found in outcomes.values()] == [  # type: ignore[union-attr]
                {"halted": True},
                {"halt": False, "live_on": True},
                {"display_id": "ABC-DEF", "state": "PENDING"},
            ]
            assert "key.check" not in results  # still in flight behind its own call
            assert child.poll() is None
            assert vm_data_bytes(child.pid) < DATA_CAP
        finally:
            for sock in silent:
                sock.close()
            for conn in idle:
                conn.close()
            stand_in.release.set()
            if checking is not None:
                checking.join(15)
    assert {"halt", "golive", "pair.status", "key.check"} <= set(stand_in.verbs)
