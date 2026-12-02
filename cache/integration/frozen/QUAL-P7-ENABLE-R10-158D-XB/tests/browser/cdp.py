"""Closed CDP transport and trusted input for the explicit Linux browser case."""

from __future__ import annotations

import asyncio
import json
import os
import select
import selectors
import shutil
import subprocess
import sys
from concurrent.futures import Future
from contextlib import ExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from deploy.router import supervisor as kernel
from websockets.asyncio.client import ClientConnection, connect

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.dash import test_server_inherited_tls as lifetime
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


type InfrastructureStage = Literal[
    "nss_setup", "chromium_spawn", "devtools_readiness", "cdp_connect", "sandbox_observation"
]
_STARTUP_BYTES = 4096
_INFRA_CATEGORIES: dict[type[BaseException], str] = {
    OSError: "OSError",
    FileNotFoundError: "FileNotFoundError",
    PermissionError: "PermissionError",
    ConnectionRefusedError: "ConnectionRefusedError",
    TimeoutError: "TimeoutError",
    RuntimeError: "RuntimeError",
    AssertionError: "AssertionError",
    subprocess.CalledProcessError: "CalledProcessError",
    subprocess.TimeoutExpired: "TimeoutExpired",
}


def _startup_stderr(raw: bytes | str) -> str:
    data = raw.encode("utf-8", errors="replace") if isinstance(raw, str) else raw
    # Only pre-readiness blank-profile diagnostics; never expose a CDP endpoint.
    data = b"\n".join(
        line
        for line in data.splitlines()
        if b"DevTools listening on" not in line and b"ws://" not in line
    )
    return data[-_STARTUP_BYTES:].decode("utf-8", errors="replace")


class BrowserInfrastructureError(RuntimeError):
    """Closed startup/kernel observations; never wraps DOM, product or owner cleanup."""

    def __init__(
        self,
        stage: InfrastructureStage,
        original: BaseException,
        stderr: bytes | str = b"",
        *,
        kernel_facts: dict[str, object] | None = None,
    ) -> None:
        number = original.errno if isinstance(original, OSError) else None
        if type(number) is not int or not 0 <= number <= 4095:
            number = None
        self.facts: dict[str, object] = {
            "stage": stage,
            "category": _INFRA_CATEGORIES.get(type(original), "OTHER"),
            "errno": number,
            "startup_stderr": _startup_stderr(stderr),
        }
        if kernel_facts is not None:
            self.facts["kernel_facts"] = kernel_facts
            self.facts["sandbox_result"] = "UNKNOWN"
        super().__init__(
            "PORTAL_BROWSER_INFRA " + json.dumps(self.facts, sort_keys=True, ensure_ascii=True)
        )


def _pidfd_live(descriptor: int) -> None:
    observed = select.poll()
    observed.register(descriptor, select.POLLIN)
    if observed.poll(0):
        raise RuntimeError("sandbox process is no longer live")


def _sandbox_process(pid: int, descriptor: int) -> dict[str, object]:
    """One CDP-selected live process; no process enumeration or private OS data."""
    _pidfd_live(descriptor)
    before = kernel._proc_group_record(pid)
    status_fd = os.open(f"/proc/{pid}/status", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        raw = os.read(status_fd, 65_537)
    finally:
        os.close(status_fd)
    if len(raw) > 65_536:
        raise RuntimeError("sandbox status observation exceeded bound")
    fields: dict[bytes, list[bytes]] = {}
    for line in raw.splitlines():
        key, _colon, value = line.partition(b":")
        if key in (b"Uid", b"NoNewPrivs", b"Seccomp", b"Seccomp_filters"):
            fields[key] = value.split()
    uids = fields.get(b"Uid", [])
    parsed_uids = (
        tuple(int(value) for value in uids)
        if len(uids) == 4 and all(value.isdigit() for value in uids)
        else None
    )

    def scalar(key: bytes) -> int | None:
        values = fields.get(key, [])
        return int(values[0]) if len(values) == 1 and values[0].isdigit() else None

    namespaces: dict[str, tuple[int, int] | None] = {}
    refusals: dict[str, int | None] = {}
    for name in ("user", "pid", "mnt", "net"):
        try:
            observed = Path(f"/proc/{pid}/ns/{name}").stat()
            namespaces[name] = (observed.st_dev, observed.st_ino)
        except OSError as error:
            namespaces[name] = None
            refusals[name] = error.errno
    after = kernel._proc_group_record(pid)
    _pidfd_live(descriptor)
    if before != after:
        raise RuntimeError("sandbox process identity changed during observation")
    return {
        "pid": pid,
        "start_ticks": before[3],
        "uids": parsed_uids,
        "no_new_privs": scalar(b"NoNewPrivs"),
        "seccomp": scalar(b"Seccomp"),
        "seccomp_filters": scalar(b"Seccomp_filters"),
        "namespaces": namespaces,
        "namespace_refusals": refusals,
    }


class CDP:
    def __init__(self, socket: ClientConnection, anchor_pid: int) -> None:
        self.socket = socket
        self.anchor_pid = anchor_pid
        self.serial = 0
        self.pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self.exception_count = 0
        self.reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for raw in self.socket:
                value = json.loads(raw)
                if "id" in value:
                    future = self.pending.pop(value["id"], None)
                    if future is not None and not future.done():
                        future.set_result(value)
                elif value.get("method") == "Runtime.exceptionThrown":
                    self.exception_count = (
                        1  # Fixed bounded observation, never free exception DATA.
                    )
        except BaseException as error:
            self._fail_pending(error)
            raise
        finally:
            self._fail_pending(ConnectionError("CDP transport closed before reply"))

    def _fail_pending(self, error: BaseException) -> None:
        for future in self.pending.values():
            if not future.done():
                future.set_exception(error)

    async def call(
        self, method: str, params: dict[str, Any] | None = None, *, session: str | None = None
    ) -> dict[str, Any]:
        self.serial += 1
        number = self.serial
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self.pending[number] = future
        value = {"id": number, "method": method, "params": params or {}}
        if session is not None:
            value["sessionId"] = session
        try:
            async with asyncio.timeout(WAIT):
                await self.socket.send(json.dumps(value))
                reply = await future
            assert "error" not in reply, "CDP command refused"
            result = reply.get("result", {})
            assert isinstance(result, dict), "CDP response result shape refused"
            return result
        finally:
            self.pending.pop(number, None)

    async def sandbox_observation(self) -> dict[str, object]:
        """Classify only this bounded kernel observation; preserve partial facts and cause."""
        facts: dict[str, object] = {}
        try:
            await self._sandbox_observation(facts)
        except Exception as original:
            raise BrowserInfrastructureError(
                "sandbox_observation", original, kernel_facts=facts
            ) from original
        return facts

    async def _sandbox_observation(self, facts: dict[str, object]) -> dict[str, object]:
        information = await self.call("SystemInfo.getProcessInfo")
        rows = information.get("processInfo")
        if not isinstance(rows, list):
            raise TypeError("CDP sandbox process identity unavailable")
        browser_pid = next(
            (
                row.get("id")
                for row in rows
                if isinstance(row, dict) and row.get("type") == "browser"
            ),
            None,
        )
        renderer_pid = next(
            (
                row.get("id")
                for row in rows
                if isinstance(row, dict) and row.get("type") == "renderer"
            ),
            None,
        )
        if type(browser_pid) is not int or browser_pid != self.anchor_pid:
            facts["identity"] = {
                "anchor_pid": self.anchor_pid,
                "cdp_browser_pid": browser_pid if type(browser_pid) is int else None,
            }
            raise RuntimeError("CDP browser differs from held original child")
        if type(renderer_pid) is not int or renderer_pid <= 0:
            facts["browser"] = {"pid": browser_pid}
            raise RuntimeError("CDP live renderer identity unavailable")
        facts["browser"] = {"pid": browser_pid}
        facts["renderer"] = {"pid": renderer_pid}
        with ExitStack() as owned:
            browser_fd = os.pidfd_open(browser_pid)
            owned.callback(os.close, browser_fd)
            renderer_fd = os.pidfd_open(renderer_pid)
            owned.callback(os.close, renderer_fd)
            browser = _sandbox_process(browser_pid, browser_fd)
            facts["browser"] = browser
            renderer = _sandbox_process(renderer_pid, renderer_fd)
            facts["renderer"] = renderer
            again = (await self.call("SystemInfo.getProcessInfo")).get("processInfo")
            if not isinstance(again, list) or not all(
                any(
                    isinstance(row, dict) and row.get("type") == kind and row.get("id") == pid
                    for row in again
                )
                for kind, pid in (("browser", browser_pid), ("renderer", renderer_pid))
            ):
                raise RuntimeError("CDP sandbox process identity retired during observation")
            _pidfd_live(browser_fd)
            _pidfd_live(renderer_fd)
            if browser["uids"] != (1000, 1000, 1000, 1000) or renderer["uids"] != (
                1000,
                1000,
                1000,
                1000,
            ):
                raise RuntimeError("sandbox UID1000 observation unconfirmed")
            if (
                browser["seccomp"] != 2
                or renderer["seccomp"] != 2
                or browser["no_new_privs"] not in (0, 1)
                or renderer["no_new_privs"] != 1
            ):
                raise RuntimeError("renderer sandbox kernel isolation unconfirmed")
            parent_filters, renderer_filters = (
                browser["seccomp_filters"],
                renderer["seccomp_filters"],
            )
            if (
                type(parent_filters) is not int
                or type(renderer_filters) is not int
                or parent_filters < 1
                or not renderer_filters > parent_filters
            ):
                raise RuntimeError("additional renderer seccomp filter unconfirmed")
        return facts

    async def observe(self, expression: str, session: str) -> object:
        reply = await self.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            session=session,
        )
        assert "exceptionDetails" not in reply, "CDP DOM observation refused"
        value: object = reply["result"].get("value")
        return value

    async def until(self, expression: str, session: str) -> None:
        # Read-only DOM observation. No callback, state, fetch, or event replacement.
        source = """new Promise(resolve => {
          const test = () => Boolean(EXPRESSION);
          if (test()) { resolve(true); return; }
          const observer = new MutationObserver(() => {
            if (test()) { observer.disconnect(); resolve(true); }
          });
          observer.observe(document, {subtree:true, childList:true,
            attributes:true, characterData:true});
        })""".replace("EXPRESSION", expression)
        assert await self.observe(source, session) is True

    async def watch_challenge(self, old_href: str, fresh_href: str, session: str) -> str:
        # Observation closure only. It touches no application variable/callback/DOM.
        source = """new Promise(resolve => {
          const link = document.querySelector('#claude-signin-link');
          const form = document.querySelector('#claude-signin-code-form');
          let href = link.getAttribute('href');
          let linkHidden = link.hasAttribute('hidden');
          let formHidden = form.hasAttribute('hidden');
          let cleared = false;
          let oldResurfaced = false;
          const observer = new MutationObserver(records => {
            const after = (record, index) => {
              for (let next = index + 1; next < records.length; next++) {
                if (records[next].target === record.target
                    && records[next].attributeName === record.attributeName)
                  return records[next].oldValue;
              }
              return record.target.getAttribute(record.attributeName);
            };
            records.forEach((record, index) => {
              if (record.target === link && record.attributeName === 'href')
                href = after(record, index);
              if (record.target === link && record.attributeName === 'hidden')
                linkHidden = after(record, index) !== null;
              if (record.target === form && record.attributeName === 'hidden')
                formHidden = after(record, index) !== null;
              if (linkHidden && formHidden) cleared = true;
              if (cleared && href === OLD && (!linkHidden || !formHidden)) oldResurfaced = true;
            });
            if (cleared && href === FRESH && !linkHidden && !formHidden) {
              observer.disconnect();
              resolve({cleared, old_resurfaced: oldResurfaced, fresh_visible:true});
            }
          });
          observer.observe(link, {attributes:true, attributeOldValue:true});
          observer.observe(form, {attributes:true, attributeOldValue:true});
        })""".replace("OLD", json.dumps(old_href)).replace("FRESH", json.dumps(fresh_href))
        reply = await self.call(
            "Runtime.evaluate",
            {"expression": source, "returnByValue": False, "awaitPromise": False},
            session=session,
        )
        assert "exceptionDetails" not in reply, "DOM observation setup refused"
        identity = reply["result"]["objectId"]
        assert type(identity) is str
        return identity

    async def challenge_observation(self, promise: str, session: str) -> object:
        reply = await self.call(
            "Runtime.awaitPromise",
            {"promiseObjectId": promise, "returnByValue": True},
            session=session,
        )
        assert "exceptionDetails" not in reply, "DOM observation completion refused"
        value: object = reply["result"]["value"]
        return value

    async def click(self, selector: str, session: str) -> None:
        document = await self.call("DOM.getDocument", session=session)
        selected = await self.call(
            "DOM.querySelector",
            {"nodeId": document["root"]["nodeId"], "selector": selector},
            session=session,
        )
        assert selected["nodeId"]
        await self.call("DOM.scrollIntoViewIfNeeded", selected, session=session)
        box = await self.call("DOM.getBoxModel", selected, session=session)
        quad = box["model"]["content"]
        x, y = sum(quad[0::2]) / 4, sum(quad[1::2]) / 4
        for kind in ("mousePressed", "mouseReleased"):
            await self.call(
                "Input.dispatchMouseEvent",
                {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1},
                session=session,
            )

    async def type(self, selector: str, value: str, session: str) -> None:
        await self.click(selector, session)
        for char in value:
            await self.call(
                "Input.dispatchKeyEvent", {"type": "char", "text": char}, session=session
            )

    async def close(self) -> None:
        failures = []
        try:
            async with asyncio.timeout(WAIT):
                await self.socket.close()
        except BaseException as error:  # noqa: BLE001 -- Finish owned cleanup and retain cancellation/primary failures.
            failures.append(error)
        try:
            async with asyncio.timeout(WAIT):
                await self.reader
        except BaseException as error:  # noqa: BLE001 -- Finish owned cleanup and retain cancellation/primary failures.
            failures.append(error)
        if failures:
            raise BaseExceptionGroup("CDP close failures", failures)


async def finish[T](task: asyncio.Task[T]) -> T:
    """Join this finite cleanup despite repeated cancellation; retain both errors."""
    cancelled: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            cancelled = cancelled or error
        except BaseException:  # noqa: BLE001 -- Finish owned cleanup and retain cancellation/primary failures.
            break
    if cancelled is not None:
        try:
            task.result()
        except BaseException as secondary:
            raise cancelled from secondary
        raise cancelled
    return task.result()


def _setup_result(result: subprocess.CompletedProcess[str], args: tuple[str, ...]) -> None:
    if result.returncode != 0:
        failure = subprocess.CalledProcessError(
            result.returncode, args, stderr=_startup_stderr(result.stderr)
        )
        raise BrowserInfrastructureError("nss_setup", failure, result.stderr) from failure


async def command(*args: str, env: dict[str, str] | None = None) -> None:
    # Original tested Linux owned-session helper handles actual child lifetime.
    task = asyncio.create_task(asyncio.to_thread(run_owned, args, env=env, timeout_s=WAIT))
    try:
        result = await finish(task)
        _setup_result(result, args)
    except BrowserInfrastructureError:
        raise
    except subprocess.TimeoutExpired as original:
        # run_owned emits this only after its original own-session cleanup completed.
        raise BrowserInfrastructureError(
            "nss_setup", original, original.stderr or b""
        ) from original
    except OSError as original:
        # Actual exec failure names this binary. Unrelated helper cleanup errors stay original.
        if original.filename not in (args[0], args[0].encode("utf-8")):
            raise
        raise BrowserInfrastructureError("nss_setup", original) from original


def _startup_feed(part: bytes, pending: bytearray, startup: bytearray) -> str | None:
    pending.extend(part)
    while b"\n" in pending:
        line, _, rest = pending.partition(b"\n")
        pending[:] = rest
        if line.startswith(b"DevTools listening on "):
            value = line.removeprefix(b"DevTools listening on ").decode("ascii")
            assert value.startswith("ws://127.0.0.1:"), "nonlocal DevTools refused"
            startup.clear()
            pending.clear()
            return value
        startup.extend(line + b"\n")
        del startup[:-_STARTUP_BYTES]
    if len(pending) > _STARTUP_BYTES:
        startup.extend(pending)
        del startup[:-_STARTUP_BYTES]
        pending.clear()
    return None


def _drain_browser(
    process: subprocess.Popen[bytes],
    wake: int,
    endpoint: Future[tuple[str, int]],
    pending: bytearray,
    startup: bytearray,
) -> None:
    assert process.stdout is not None
    assert process.stderr is not None
    deadline = SystemClock().monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    with selectors.DefaultSelector() as selector:
        selector.register(wake, selectors.EVENT_READ, "wake")
        selector.register(process.stdout, selectors.EVENT_READ, "stdout")
        selector.register(process.stderr, selectors.EVENT_READ, "stderr")
        while True:
            timeout = None
            if not endpoint.done():
                timeout = (deadline - SystemClock().monotonic_ns()) / 1_000_000_000
                if timeout <= 0:
                    raise TimeoutError("Chromium DevTools readiness expired")
            events = selector.select(timeout)
            if not events:
                raise TimeoutError("Chromium DevTools readiness expired")
            for key, _mask in events:
                if key.data == "wake":
                    os.read(wake, 1)
                    return
                part = os.read(key.fd, 65536)
                if not part:
                    selector.unregister(key.fileobj)
                    if key.data == "stderr":
                        raise RuntimeError("Chromium stderr ended before fixture release")
                elif key.data == "stderr" and not endpoint.done():
                    value = _startup_feed(part, pending, startup)
                    if value is not None:
                        endpoint.set_result((value, process.pid))


def _browser_owner(arguments: list[str], wake: int, endpoint: Future[tuple[str, int]]) -> None:
    """Drain physical pipes, retaining the original WNOWAIT process-group anchor."""
    entered = False
    pending, startup = bytearray(), bytearray()
    try:
        with lifetime._owned_process(arguments, pass_fds=()) as process:
            entered = True
            try:
                _drain_browser(process, wake, endpoint, pending, startup)
            except Exception as original:
                if not endpoint.done():
                    raise BrowserInfrastructureError(
                        "devtools_readiness", original, bytes(startup + pending)
                    ) from original
                raise
    except BaseException as original:
        spawn_failure = (
            not entered
            and isinstance(original, OSError)
            and original.filename in (arguments[0], arguments[0].encode("utf-8"))
        )
        failure = (
            BrowserInfrastructureError(("chromium_spawn"), original) if spawn_failure else original
        )
        if not endpoint.done():
            endpoint.set_exception(failure)
        if failure is not original:
            raise failure from original
        raise


@asynccontextmanager
async def chromium(root: Path, ca: Path) -> AsyncIterator[CDP]:
    if (os.getuid(), os.geteuid()) != (1000, 1000):
        original = RuntimeError(
            f"browser fixture requires UID1000; actual uid={os.getuid()} euid={os.geteuid()}"
        )
        raise BrowserInfrastructureError("chromium_spawn", original) from original
    home = root / "browser-home"
    database = home / ".pki/nssdb"
    env = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_CACHE_HOME": str(home / ".cache"),
    }
    resources = _BrowserResources(root, home)
    try:
        await finish(asyncio.create_task(asyncio.to_thread(_prepare_profile, resources)))
        try:
            reader, writer = os.pipe2(os.O_CLOEXEC)
        except OSError as original:
            raise BrowserInfrastructureError("chromium_spawn", original) from original
        resources.reader, resources.writer = reader, writer
        await command(
            "/usr/bin/certutil", "-N", "--empty-password", "-d", "sql:" + str(database), env=env
        )
        await command(
            "/usr/bin/certutil",
            "-A",
            "-d",
            "sql:" + str(database),
            "-n",
            "closed-portal-test-ca",
            "-t",
            "C,,",
            "-i",
            str(ca),
            env=env,
        )
        arguments = [
            "/usr/bin/env",
            "-i",
            *(key + "=" + value for key, value in env.items()),
            "/usr/bin/chromium",
            "--headless=new",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--remote-debugging-address=127.0.0.1",
            "--remote-debugging-port=0",
            "--user-data-dir=" + str(home / "profile"),
            "about:blank",
        ]
        endpoint: Future[tuple[str, int]] = Future()
        worker = asyncio.create_task(asyncio.to_thread(_browser_owner, arguments, reader, endpoint))
        resources.worker = worker
        endpoint_waiter = asyncio.wrap_future(endpoint)
        resources.endpoint_waiter = endpoint_waiter
        try:
            async with asyncio.timeout(WAIT):
                address, anchor_pid = await asyncio.shield(endpoint_waiter)
        except BrowserInfrastructureError:
            raise
        except Exception as original:
            raise BrowserInfrastructureError("devtools_readiness", original) from original
        try:
            connection = await connect(address, open_timeout=WAIT, close_timeout=WAIT)
        except Exception as original:
            raise BrowserInfrastructureError("cdp_connect", original) from original
        client = CDP(connection, anchor_pid)
        resources.client = client
        yield client
    finally:
        primary = sys.exception()

        try:
            await finish(asyncio.create_task(_browser_cleanup(resources, primary)))
        except BaseException as secondary:
            if primary is not None and secondary is not primary:
                raise primary from secondary
            raise


@dataclass
class _BrowserResources:
    root: Path
    home: Path
    reader: int | None = None
    writer: int | None = None
    worker: asyncio.Task[None] | None = None
    client: CDP | None = None
    endpoint_waiter: asyncio.Future[tuple[str, int]] | None = None
    home_owned: bool = False
    home_identity: tuple[int, int] | None = None


def _prepare_profile(resources: _BrowserResources) -> None:
    try:
        resources.home.mkdir(mode=0o700)  # Existing foreign paths are never adopted.
        resources.home_owned = True
        born = resources.home.stat(follow_symlinks=False)
        resources.home_identity = born.st_dev, born.st_ino
        (resources.home / ".pki").mkdir(mode=0o700)
        (resources.home / ".pki/nssdb").mkdir(mode=0o700)
    except OSError as original:
        raise BrowserInfrastructureError("nss_setup", original) from original


def _release_endpoint(waiter: asyncio.Future[tuple[str, int]] | None) -> None:
    if waiter is not None:
        if waiter.done() and not waiter.cancelled():
            waiter.exception()
        elif not waiter.done():
            waiter.cancel()


def _close_descriptors(descriptors: tuple[int | None, int | None]) -> list[BaseException]:
    failures: list[BaseException] = []
    for descriptor in descriptors:
        if descriptor is None:
            continue
        try:
            os.close(descriptor)
        except OSError as error:
            failures.append(error)
    return failures


def _remove_profile(resources: _BrowserResources) -> None:
    home, root = resources.home, resources.root
    assert resources.home_owned
    assert home.resolve().parent == root.resolve()
    observed = home.stat(follow_symlinks=False)
    assert resources.home_identity == (observed.st_dev, observed.st_ino)
    shutil.rmtree(home)


async def _browser_cleanup(resources: _BrowserResources, primary: BaseException | None) -> None:
    reader, writer = resources.reader, resources.writer
    worker, client = resources.worker, resources.client
    endpoint_waiter = resources.endpoint_waiter
    failures = []
    if client is not None:
        try:
            await client.close()
        except BaseException as error:  # noqa: BLE001 -- Finish owned cleanup and retain cancellation/primary failures.
            failures.append(error)
    retired = worker is None
    if worker is not None:
        try:
            assert writer is not None
            os.write(writer, b"x")
        except BaseException as error:  # noqa: BLE001 -- Finish owned cleanup and retain cancellation/primary failures.
            failures.append(error)
        try:
            await finish(worker)
            retired = True  # Original helper returned after group quiet/reap/pipes closed.
        except BaseException as error:  # noqa: BLE001 -- Finish owned cleanup and retain cancellation/primary failures.
            if error is not primary:
                failures.append(error)
    _release_endpoint(endpoint_waiter)
    failures.extend(_close_descriptors((reader, writer)))
    if retired and resources.home_owned:
        try:
            await asyncio.to_thread(_remove_profile, resources)
        except BaseException as error:  # noqa: BLE001 -- Finish owned cleanup and retain cancellation/primary failures.
            failures.append(error)
    if failures:
        raise BaseExceptionGroup("browser fixture cleanup", failures)
