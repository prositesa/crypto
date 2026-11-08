# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""trader-sbox-health relays the actual sbx status word; it never claims READY itself.

PLAN 4.1 healthcheck-cmd plus Root ACK c49baf55 "health": the real
trader_safebox.sbx._write_status bytes for every closed word, the 30 s age bound (a future
at_ns is not older), every malformed, symlinked, linked, oversized or missing file as missing
with no echo, a closed argv and no socket.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from deploy.router import sbox_health as health

if TYPE_CHECKING:
    from trader_safebox.vault.clock import Clock

ROOT = Path(__file__).resolve().parents[3]
DEPLOY = ROOT / "deploy/router"
SCRIPT = DEPLOY / "sbox_health.py"
NOW = 1_794_000_000_123_456_789
WORDS = ("READY", "KEY_MISSING", "UNRESTORED", "HALT", "LIVE_OFF")
SECOND_NS = 1_000_000_000
MALFORMED = {
    "empty": b"",
    "newline-only": b"\n",
    "no-newline": b'{"at_ns":%d,"word":"READY"}' % NOW,
    "crlf": b'{"at_ns":%d,"word":"READY"}\r\n' % NOW,
    "two-newlines": b'{"at_ns":%d,"word":"READY"}\n\n' % NOW,
    "spaces": b'{"at_ns": %d, "word": "READY"}\n' % NOW,
    "reordered": b'{"word":"READY","at_ns":%d}\n' % NOW,
    "string-at-ns": b'{"at_ns":"%d","word":"READY"}\n' % NOW,
    "float-at-ns": b'{"at_ns":%d.0,"word":"READY"}\n' % NOW,
    "leading-zero": b'{"at_ns":0%d,"word":"READY"}\n' % NOW,
    "negative": b'{"at_ns":-%d,"word":"READY"}\n' % NOW,
    "twenty-digits": b'{"at_ns":12345678901234567890,"word":"READY"}\n',
    "unknown-word": b'{"at_ns":%d,"word":"OK"}\n' % NOW,
    "unknown-live": b'{"at_ns":%d,"word":"LIVE"}\n' % NOW,
    "suffixed-word": b'{"at_ns":%d,"word":"READYX"}\n' % NOW,
    "lowercase-word": b'{"at_ns":%d,"word":"ready"}\n' % NOW,
    "padded-word": b'{"at_ns":%d,"word":"READY "}\n' % NOW,
    "escaped-word": b'{"at_ns":%d,"word":"\\u0052EADY"}\n' % NOW,
    "extra-field": b'{"at_ns":%d,"word":"READY","extra":1}\n' % NOW,
    "no-word": b'{"at_ns":%d}\n' % NOW,
    "no-at-ns": b'{"word":"READY"}\n',
    "array": b'[{"at_ns":%d,"word":"READY"}]\n' % NOW,
    "bom": b'\xef\xbb\xbf{"at_ns":%d,"word":"READY"}\n' % NOW,
    "trailing-nul": b'{"at_ns":%d,"word":"READY"}\n\x00' % NOW,
    "oversize": b'{"at_ns":%d,"word":"READY"}\n' % NOW + b" " * 64,
}


class FixedClock:
    """A SafeBox Clock reading one fixed instant."""

    def __init__(self, at_ns: int) -> None:
        self.at_ns = at_ns

    def now_utc_ns(self) -> int:
        return self.at_ns

    def monotonic_ns(self) -> int:
        return self.at_ns


def system_now_ns() -> int:
    from trader_safebox.vault.clock import SystemClock  # noqa: PLC0415 -- SafeBox's actual clock boundary.

    return SystemClock().now_utc_ns()


def write_actual(run: Path, word: str, clock: Clock) -> Path:
    """The real IMAGE producer (sbx._write_status) writes status.json into ``run``."""
    from trader_safebox import sbx  # noqa: PLC0415 -- Real producer; stdlib-only rows stay independent.

    run.mkdir(exist_ok=True)
    layout = sbx.Layout(state=run, local_run=run, gate_address="unused", root_address="unused")
    sbx._write_status(layout, word, clock)
    return run / "status.json"


@pytest.mark.parametrize("word", WORDS)
def test_actual_writer_output_of_every_closed_word_is_relayed_unchanged(
    tmp_path: Path, word: str
) -> None:
    path = write_actual(tmp_path / "run", word, FixedClock(NOW))
    assert health.judge(path.read_bytes(), NOW) == word
    assert health.probe(str(path), NOW) == word


@pytest.mark.parametrize("word", WORDS)
def test_main_prints_exactly_the_fresh_actual_word_and_exits_zero(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    word: str,
) -> None:
    path = write_actual(tmp_path / "run", word, FixedClock(system_now_ns()))
    monkeypatch.setattr(health, "STATUS_PATH", str(path))
    assert health.main([]) == health.EXIT_HEALTHY == 0
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == (word + "\n", "")


@pytest.mark.parametrize("word", WORDS)
def test_actual_output_older_than_30s_by_one_ns_is_unhealthy_and_silent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    word: str,
) -> None:
    assert health.MAX_AGE_NS == 30 * SECOND_NS
    path = write_actual(tmp_path / "run", word, FixedClock(NOW))
    assert health.probe(str(path), NOW + health.MAX_AGE_NS) == word
    assert health.probe(str(path), NOW + health.MAX_AGE_NS + 1) is None
    stale = write_actual(
        tmp_path / "stale", word, FixedClock(system_now_ns() - health.MAX_AGE_NS - SECOND_NS)
    )
    monkeypatch.setattr(health, "STATUS_PATH", str(stale))
    assert health.main([]) == health.EXIT_UNHEALTHY == 1
    assert capsys.readouterr() == ("", "")


def test_age_bound_is_inclusive_30s_and_a_future_stamp_is_not_older() -> None:
    raw = b'{"at_ns":%d,"word":"HALT"}\n' % NOW  # The fixed form of sbx._write_status.
    assert health.judge(raw, NOW) == "HALT"
    assert health.judge(raw, NOW + health.MAX_AGE_NS) == "HALT"
    assert health.judge(raw, NOW + health.MAX_AGE_NS + 1) is None
    assert health.judge(raw, NOW - 3600 * SECOND_NS) == "HALT"


@pytest.mark.parametrize("word", WORDS)
def test_future_actual_at_ns_is_not_older_than_30s_and_only_relays_its_word(
    tmp_path: Path, word: str
) -> None:
    path = write_actual(tmp_path / "run", word, FixedClock(NOW + 3600 * SECOND_NS))
    assert health.probe(str(path), NOW) == word


def test_missing_status_is_unhealthy_and_silent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for path in (tmp_path / "status.json", tmp_path / "absent-run" / "status.json"):
        assert health.probe(str(path), NOW) is None
        monkeypatch.setattr(health, "STATUS_PATH", str(path))
        assert health.main([]) == 1
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("payload", MALFORMED.values(), ids=MALFORMED.keys())
def test_status_bytes_other_than_the_exact_writer_form_are_missing(payload: bytes) -> None:
    assert health.judge(payload, NOW) is None


@pytest.mark.parametrize("payload", MALFORMED.values(), ids=MALFORMED.keys())
def test_malformed_status_file_is_unhealthy_and_never_echoed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    payload: bytes,
) -> None:
    path = tmp_path / "status.json"
    path.write_bytes(payload)
    assert health.probe(str(path), NOW) is None
    monkeypatch.setattr(health, "STATUS_PATH", str(path))
    assert health.main([]) == 1
    assert capsys.readouterr() == ("", "")


def test_symlink_to_fresh_actual_output_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    target = write_actual(tmp_path / "real", "READY", FixedClock(system_now_ns()))
    link = tmp_path / "run" / "status.json"
    link.parent.mkdir()
    link.symlink_to(target)
    monkeypatch.setattr(health, "STATUS_PATH", str(target))
    assert health.main([]) == 0
    assert capsys.readouterr() == ("READY\n", "")
    monkeypatch.setattr(health, "STATUS_PATH", str(link))
    assert health.main([]) == 1
    assert capsys.readouterr() == ("", "")


def test_second_hard_link_to_actual_output_is_refused(tmp_path: Path) -> None:
    path = write_actual(tmp_path / "run", "KEY_MISSING", FixedClock(NOW))
    other = tmp_path / "other.json"
    os.link(path, other)
    assert health.probe(str(path), NOW) is None
    other.unlink()
    assert health.probe(str(path), NOW) == "KEY_MISSING"


@pytest.mark.parametrize("kind", ["fifo", "directory"])
def test_non_regular_status_is_refused_without_blocking(tmp_path: Path, kind: str) -> None:
    path = tmp_path / "status.json"
    if kind == "fifo":
        os.mkfifo(path)
    else:
        path.mkdir()
    result: list[str | None] = []
    worker = threading.Thread(target=lambda: result.append(health.probe(str(path), NOW)))
    worker.daemon = True
    worker.start()
    worker.join(10)
    assert not worker.is_alive()
    assert result == [None]


def test_oversized_regular_file_is_read_only_to_the_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "status.json"
    path.write_bytes(b'{"at_ns":%d,"word":"READY"}\n' % NOW + b" " * (1 << 20))
    reads: list[int] = []
    real_read = os.read

    def counted(descriptor: int, size: int) -> bytes:
        data = real_read(descriptor, size)
        reads.append(len(data))
        return data

    with monkeypatch.context() as patch:
        patch.setattr(os, "read", counted)
        assert health.probe(str(path), NOW) is None
    assert sum(reads) == health.MAX_STATUS_BYTES + 1


@pytest.mark.parametrize(
    "argv", [["READY"], ["--help"], [""], ["/run/sbox-local/status.json"], ["a", "b"]]
)
def test_any_argument_is_refused_before_any_read_and_never_echoed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    calls: list[str] = []

    def fake_probe(path: str, now_ns: int) -> str:
        calls.append(path)
        assert now_ns > 0
        return "READY"

    monkeypatch.setattr(health, "probe", fake_probe)
    assert health.main(argv) == 1
    assert calls == []
    assert capsys.readouterr() == ("", "")
    assert health.main([]) == 0  # The same fake is reached without arguments.
    assert calls == [health.STATUS_PATH]
    assert capsys.readouterr() == ("READY\n", "")


def test_installed_command_refuses_an_argument_with_no_output() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), "READY"],
        check=False,
        capture_output=True,
        timeout=30,
    )
    assert (result.returncode, result.stdout, result.stderr) == (1, b"", b"")


def test_unexpected_failure_is_unhealthy_and_never_echoed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def failing_probe(path: str, now_ns: int) -> str:
        message = "native detail " + path + str(now_ns)
        raise RuntimeError(message)

    monkeypatch.setattr(health, "probe", failing_probe)
    assert health.main([]) == 1
    assert capsys.readouterr() == ("", "")


def test_tool_is_stdlib_only_without_socket_network_or_product_import() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    tree = ast.parse(text)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            modules.add(node.module or "")
    assert modules == {"__future__", "os", "re", "stat", "sys", "time", "typing", "collections.abc"}
    roots = {name.split(".")[0] for name in modules}
    assert roots.isdisjoint(
        {"socket", "http", "urllib", "ssl", "asyncio", "selectors", "subprocess", "ftplib"}
    )
    assert not any(name.startswith("trader") for name in roots)
    calls = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert not any(
        isinstance(func, ast.Name) and func.id in {"open", "exec", "eval", "__import__"}
        for func in calls
    )
    opens = [func for func in calls if isinstance(func, ast.Attribute) and func.attr == "open"]
    assert len(opens) == 1
    assert health.STATUS_PATH == "/run/sbox-local/status.json"
    assert health.WORDS == WORDS
    assert (
        text.splitlines()[0]
        == (DEPLOY / "supervisor_image.py").read_text(encoding="utf-8").splitlines()[0]
    )


def test_tool_never_names_ready_outside_the_closed_word_table() -> None:
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    words = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value in WORDS and id(node) not in docstrings
    ]
    assert len(words) == len(WORDS)
    table = next(
        node.value
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "WORDS"
    )
    assert isinstance(table, ast.Tuple)
    assert {id(element) for element in table.elts} == {id(node) for node in words}
