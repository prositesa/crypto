# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""trader-sbox-health relays the actual sbx status word; it never claims READY itself.

PLAN 4.1 healthcheck-cmd plus Root ACK c49baf55 "health": the real
trader_safebox.sbx._write_status bytes for every closed word, the 30 s age bound (a future
at_ns is not older), every malformed, symlinked, linked, oversized or missing file as missing
with no echo, a closed argv, no socket, and the role-aware health.sh dispatch.
"""

from __future__ import annotations

import ast
import contextlib
import json
import os
import signal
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
HEALTH_SH = DEPLOY / "health.sh"
NOW = 1_794_000_000_123_456_789
WORDS = ("READY", "KEY_MISSING", "UNRESTORED", "HALT", "LIVE_OFF")
SECOND_NS = 1_000_000_000
REAP_TIMEOUT_S = 60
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


def run_bounded(
    command: list[str], *, timeout_s: float, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Run ``command`` in its own session and, past ``timeout_s``, kill the whole session.

    AGENTS lesson 6, the run_bounded pattern of tests/unit/scaffold/test_hypothesis.py:
    ``subprocess.run(timeout=...)`` can wait forever when a process the shell started still
    holds the output pipes. Killing the session closes them and the original TimeoutExpired is
    raised, so a hung shell fails here instead of holding the leg until its time limit.
    """
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.communicate(timeout=REAP_TIMEOUT_S)
            raise
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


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
    result = run_bounded([sys.executable, "-I", "-B", str(SCRIPT), "READY"], timeout_s=30)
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


def test_health_sh_has_valid_shell_syntax() -> None:
    result = run_bounded(["sh", "-n", str(HEALTH_SH)], timeout_s=10)
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")


def test_health_sh_dispatches_sbox_from_the_root_only_image_role_record() -> None:
    text = HEALTH_SH.read_text(encoding="utf-8")
    image = (DEPLOY / "supervisor_image.py").read_text(encoding="utf-8")
    assert '_ROLE_DIRECTORY: Final = Path("/run/trader-image-control")' in image
    assert 'os.replace(name, "role.json", src_dir_fd=directory, dst_dir_fd=directory)' in image
    assert 'raw = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\\n")' in image
    assert "image_role=/run/trader-image-control/role.json" in text
    assert '[ -f "$image_role" ] && [ ! -L "$image_role" ]' in text
    # Supplement 1c5aa56b "health": the raw role JSON never directly executes the status reader;
    # it only chooses the non-authoritative --health-sbox dispatch, whose native guard decides.
    assert "/usr/local/bin/trader-sbox-health" not in text
    assert text.count("--health-sbox ;;") == 1
    assert text.count("--health-workshop ;;") == 1  # ROOT_BENCH_LEAF_ACK Q-B7 role cofactor
    assert text.count("exec env -i") == 4
    brain = text.index("--health-brain")
    sbox = text.index("--health-sbox ;;")
    workshop = text.index("--health-workshop ;;")
    vps = text.rindex("supervisor_image.py --health\n")
    assert brain < sbox < workshop < vps
    branch = text[text.index("exec env -i", brain + 1) : sbox]
    assert branch.startswith(
        "exec env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TZ=UTC PYTHONUTF8=1 HOME=/"
    )
    assert "/usr/local/bin/python3 -I -B /usr/local/lib/trader-vps/supervisor_image.py" in branch
    docker = (DEPLOY / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY --chmod=0755 sbox_health.py /usr/local/bin/trader-sbox-health\n" in docker


def test_health_sbox_runs_the_reader_only_after_the_original_live_role_guard() -> None:
    image = (DEPLOY / "supervisor_image.py").read_text(encoding="utf-8")
    assert 'SBOX_HEALTH: Final = Path("/usr/local/bin/trader-sbox-health")' in image
    tree = ast.parse(image)
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    first = functions["_health"].body[1]  # after the docstring
    assert isinstance(first, ast.If)
    assert ast.unparse(first.test) == "words == ('--health-sbox',)"
    assert [ast.unparse(node) for node in first.body] == [
        "_require_live_role(k, 'sbox')",
        "_sbox_health()",
        "raise ImageError('IMAGE sbox health exec refused')",
    ]
    reader = [ast.unparse(node) for node in functions["_sbox_health"].body[1:]]
    assert reader == [
        "_regular(SBOX_HEALTH, 0, 493, read=False)",
        "os.execve(SBOX_HEALTH, (str(SBOX_HEALTH),), _ENV)",
    ]
    callers = [
        name
        for name, node in functions.items()
        if any(
            isinstance(call, ast.Call) and ast.unparse(call.func) == "_sbox_health"
            for call in ast.walk(node)
        )
    ]
    assert callers == ["_health"]


def role_record(role: str, stage: str = "LIVE") -> str:
    """The canonical IMAGE role record, as supervisor_image._role_write encodes it."""
    record = {
        "format": "trader.image-role.v1",
        "role": role,
        "stage": stage,
        "boot_id": "01234567-89ab-cdef-0123-456789abcdef",
        "namespace": "pid:[4026531836]",
        "pid": 41,
        "start_ticks": 97,
        "parent_pid": 1,
        "parent_start_ticks": 5,
        "generation": "0123456789abcdef0123456789abcdef",
    }
    return json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"


@pytest.mark.parametrize(
    ("role_state", "expected"),
    [
        ("sbox-live", "sbox scrubbed 4"),
        ("sbox-pending", "sbox scrubbed 4"),
        ("vps-live", "vps"),
        ("brain-marker", "brain"),
        ("no-record", "vps"),
        ("symlinked-sbox", "vps"),
        ("foreign-format-sbox", "vps"),
        ("unterminated-sbox", "vps"),
    ],
)
def test_health_sh_execs_the_sbox_word_only_for_the_actual_sbox_role(
    tmp_path: Path, role_state: str, expected: str
) -> None:
    control, fakes = tmp_path / "control", tmp_path / "bin"
    control.mkdir()
    fakes.mkdir()
    record = control / "role.json"
    brain = tmp_path / "brain-role"
    if role_state == "sbox-live":
        record.write_text(role_record("sbox"), encoding="utf-8")
    elif role_state == "sbox-pending":
        record.write_text(role_record("sbox", "PENDING"), encoding="utf-8")
    elif role_state == "vps-live":
        record.write_text(role_record("vps"), encoding="utf-8")
    elif role_state == "brain-marker":
        brain.write_text("brain\n", encoding="utf-8")
        record.write_text(role_record("brain"), encoding="utf-8")
    elif role_state == "symlinked-sbox":
        real = tmp_path / "elsewhere.json"
        real.write_text(role_record("sbox"), encoding="utf-8")
        record.symlink_to(real)
    elif role_state == "foreign-format-sbox":
        record.write_text(
            role_record("sbox").replace("trader.image-role.v1", "other.role.v1"),
            encoding="utf-8",
        )
    elif role_state == "unterminated-sbox":
        record.write_text(role_record("sbox").rstrip("\n"), encoding="utf-8")
    fake_python = fakes / "python3"
    fake_python.write_text(
        "#!/bin/sh\n"
        "case $* in *--health-brain) echo brain ;;"
        ' *--health-sbox) echo "sbox ${SBOX_HEALTH_CANARY-scrubbed} $#" ;;'
        " *--health) echo vps ;; *) echo other ;; esac\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)
    replacements = {
        "/run/brain/role": brain.as_posix(),
        "/run/trader-image-control/role.json": record.as_posix(),
        "/usr/local/bin/python3": fake_python.as_posix(),
    }
    text = HEALTH_SH.read_text(encoding="utf-8")
    for original, replacement in replacements.items():
        assert original in text
        text = text.replace(original, replacement)
    script = tmp_path / "health.sh"
    script.write_text(text, encoding="utf-8", newline="\n")
    environment = {"PATH": os.environ["PATH"], "SBOX_HEALTH_CANARY": "inherited"}
    result = run_bounded(["sh", str(script)], timeout_s=30, env=environment)
    assert (result.returncode, result.stdout.decode("ascii").strip()) == (0, expected)
    assert result.stderr == b""


@pytest.mark.parametrize(
    ("role_state", "expected"),
    [
        ("workshop-live", "workshop 4"),
        ("workshop-pending", "workshop 4"),  # the native live-role guard decides, not the shell
        ("sbox-live", "sbox"),
        ("vps-live", "vps"),
        ("no-record", "vps"),
        ("symlinked-workshop", "vps"),
        ("foreign-format-workshop", "vps"),
        ("unterminated-workshop", "vps"),
    ],
)
def test_health_sh_execs_the_workshop_word_only_for_the_actual_workshop_role(
    tmp_path: Path, role_state: str, expected: str
) -> None:
    control, fakes = tmp_path / "control", tmp_path / "bin"
    control.mkdir()
    fakes.mkdir()
    record = control / "role.json"
    role, _, stage = role_state.partition("-")
    if role_state == "symlinked-workshop":
        real = tmp_path / "elsewhere.json"
        real.write_text(role_record("workshop"), encoding="utf-8")
        record.symlink_to(real)
    elif role_state == "foreign-format-workshop":
        record.write_text(
            role_record("workshop").replace("trader.image-role.v1", "other.role.v1"),
            encoding="utf-8",
        )
    elif role_state == "unterminated-workshop":
        record.write_text(role_record("workshop").rstrip("\n"), encoding="utf-8")
    elif role_state != "no-record":
        record.write_text(
            role_record(role, "PENDING" if stage == "pending" else "LIVE"), encoding="utf-8"
        )
    fake_python = fakes / "python3"
    fake_python.write_text(
        "#!/bin/sh\n"
        'case $* in *--health-workshop) echo "workshop $#" ;; *--health-sbox) echo sbox ;;'
        " *--health) echo vps ;; *) echo other ;; esac\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)
    replacements = {
        "/run/brain/role": (tmp_path / "no-brain-role").as_posix(),
        "/run/trader-image-control/role.json": record.as_posix(),
        "/usr/local/bin/python3": fake_python.as_posix(),
    }
    text = HEALTH_SH.read_text(encoding="utf-8")
    for original, replacement in replacements.items():
        assert original in text
        text = text.replace(original, replacement)
    script = tmp_path / "health.sh"
    script.write_text(text, encoding="utf-8", newline="\n")
    result = run_bounded(["sh", str(script)], timeout_s=30, env={"PATH": os.environ["PATH"]})
    assert (result.returncode, result.stdout.decode("ascii").strip()) == (0, expected)
    assert result.stderr == b""
