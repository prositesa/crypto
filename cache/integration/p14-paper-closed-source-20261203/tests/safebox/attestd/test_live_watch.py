"""P78-2 R8: the live sign-in-prompt stop and the minimal live lockdown watch (s11, M23).

The oracles are L0 ``trader_domain.brain_cli`` (``live_stop_reason`` for the prompt, the claude
stream parser with ``lockdown_fault`` and ``classify`` for the lockdown) over the S01-S26 corpus
and the refusal cells of test_answer. Real Linux pipes and a writer thread that keeps its pipes
open prove that a stop comes before EOF; the server tests prove that a record which skipped the
watch is refused.
"""

import asyncio
import json
import os
import threading
from pathlib import Path
from typing import Final, cast

import pytest

from tests.safebox.attestd.test_answer import CLAUDE_CELLS, FIXTURES, NOW, claude_stream
from tests.safebox.attestd.test_drain import LIMITS, Child, closed
from tests.safebox.attestd.test_server import Sink
from tests.safebox.attestd.test_server_output import (
    CHARTER,
    DECISION,
    ExecBackend,
    exchange,
    request,
    unframe,
)
from tests.safebox.attestd.test_slots import profiles
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    RunnerStop,
    classify,
    live_stop_reason,
    lockdown_fault,
    parse_stdout,
)
from trader_domain.brain_specs import AGY_SPEC, CLAUDE_SPEC
from trader_domain.brain_wire import BrainReason
from trader_safebox import wire
from trader_safebox.attestd.drain import DRAIN_STOPS, Drained, DrainError, drain_owned_pipes
from trader_safebox.attestd.live_watch import (
    PARTIAL_LINE_BYTES,
    LiveScan,
    LiveWatch,
    LiveWatchError,
    watch_for,
)
from trader_safebox.attestd.output import read_sealed
from trader_safebox.attestd.protocol import BoundCall, CallBody, CallRun
from trader_safebox.attestd.render import render_prompt
from trader_safebox.attestd.reply import OutputStop, decode_output
from trader_safebox.attestd.server import (
    AttestServer,
    ExecutedCall,
    ExecutionPort,
    ServiceRefusedError,
)
from trader_safebox.attestd.slots import SlotPool
from trader_safebox.attestd.spawn_profile import ALL_KIND_NAMES, LaunchProfile, RunKind

LIVE_DEADLINE_S: Final = 5.0
TABLE: Final = profiles()
CLAUDE: Final = TABLE.for_peer(1131)
AGY: Final = TABLE.for_peer(1132)
CLAUDE_WATCH: Final = watch_for(CLAUDE, wire.CallKind.FINAL.value)
AGY_WATCH: Final = watch_for(AGY, wire.CallKind.FINAL.value)
S11: Final = json.loads((FIXTURES / "agy_cli" / "s11-signed-out-live-stop.json").read_text("utf-8"))
S11_STDERR: Final = "".join(f"{line}\n" for line in S11["input"]["stderr_lines"])
PROMPT: Final = "Authentication required. Please visit the URL to log in:"
PASTE: Final = "Or, paste the authorization code here and press Enter:"


def fixture_text(path: Path, stream: str) -> str:
    lines = json.loads(path.read_text(encoding="utf-8"))["input"][f"{stream}_lines"]
    return "".join(f"{line}\n" for line in lines)


def drain_live(child: Child, watch: LiveWatch) -> tuple[Drained, bool, tuple[int, int]]:
    """Drain with ``watch``; also whether the child still held its pipes when the drain ended."""
    descriptors = child.start()

    async def run() -> tuple[Drained, bool]:
        result = await asyncio.wait_for(
            drain_owned_pipes(*descriptors, limits=LIMITS, watch=watch), timeout=LIVE_DEADLINE_S
        )
        assert child.thread is not None
        return result, child.thread.is_alive()

    try:
        result, holding = asyncio.run(run())
    finally:
        if child.hold_open is not None:
            child.hold_open.set()
        child.join()
    return result, holding, descriptors


def held(stdout: bytes = b"", stderr: bytes = b"", *, stderr_first: bool = True) -> Child:
    child = Child(stdout=stdout, stderr=stderr, stderr_first=stderr_first)
    child.hold_open = threading.Event()
    return child


def scan_prompt(watch: LiveWatch, text: str, *, step: int | None = None) -> bool:
    """The live prompt stop over ``text``, fed whole or ``step`` bytes at a time, EOF last."""
    data = text.encode("utf-8")
    scan = LiveScan(watch)
    size = step or max(len(data), 1)
    for end in range(size, len(data), size):
        if scan.prompt(data, end, eof=False):
            return True
    return scan.prompt(data, len(data), eof=True)


def first_breach(text: str, *, step: int | None = None) -> int | None:
    data = text.encode("utf-8")
    scan = LiveScan(CLAUDE_WATCH)
    size = step or max(len(data), 1)
    for end in range(size, len(data), size):
        found = scan.breach(data, end, eof=False)
        if found is not None:
            return found
    return scan.breach(data, len(data), eof=True)


def l0_claude(text: str, signal: int | None = 15) -> tuple[BrainReason | None, str | None]:
    parse = parse_stdout(ProviderId.CLAUDE_CLI, text)
    found = classify(ProviderId.CLAUDE_CLI, None, signal, text[-8192:], "", parse, now_utc=NOW)
    return found.reason, found.detail_code


# --- the watch of a call ----------------------------------------------------------------------


def test_the_watch_comes_from_the_pinned_rows_and_equals_the_l0_spec() -> None:
    assert (
        LiveWatch(AGY_SPEC.sign_in_prompts, lockdown=False),
        LiveWatch(CLAUDE_SPEC.sign_in_prompts, lockdown=True),
    ) == (AGY_WATCH, CLAUDE_WATCH)
    for kind in ALL_KIND_NAMES:
        frozen = kind in (RunKind.STATUS.value, RunKind.VERSION.value)
        assert watch_for(CLAUDE, kind).lockdown is not frozen
        for row in TABLE.profiles:
            if row.provider != "claude_cli":
                assert watch_for(row, kind) == LiveWatch(row.sign_in_prompts, lockdown=False)


@pytest.mark.parametrize(
    ("prompts", "lockdown"),
    [
        (["x"], False),
        (("",), False),
        (("(",), False),
        (("x*",), False),
        ((7,), False),
        (("x",), 1),
    ],
    ids=["list", "empty", "bad-regex", "matches-empty", "not-text", "lockdown-int"],
)
def test_an_invalid_watch_is_refused(prompts: object, lockdown: object) -> None:
    with pytest.raises(LiveWatchError):
        LiveWatch(prompts, lockdown)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("profile", "kind"),
    [("profile", "FINAL"), (CLAUDE, "final"), (CLAUDE, wire.CallKind.FINAL)],
    ids=["not-profile", "unknown-kind", "kind-member"],
)
def test_watch_for_refuses_a_foreign_profile_or_kind(profile: object, kind: object) -> None:
    with pytest.raises(LiveWatchError):
        watch_for(cast("LaunchProfile", profile), cast("str", kind))


# --- the sign-in prompt stop (s11) -----------------------------------------------------------


def test_s11_the_agy_sign_in_prompt_stops_the_drain_at_once_before_eof() -> None:
    result, holding, descriptors = drain_live(held(stderr=S11_STDERR.encode()), AGY_WATCH)
    assert result.stop is OutputStop.SIGN_IN_PROMPT
    assert not result.lockdown
    assert holding, "the drain waited for EOF instead of stopping at the prompt"
    assert result.stderr.startswith(PROMPT.encode())
    assert all(closed(descriptor) for descriptor in descriptors)
    # The L0 runner maps the stop to its own RunnerStop and classifies NOT_SIGNED_IN.
    stop = RunnerStop(result.stop.value)
    assert stop is RunnerStop.SIGN_IN_PROMPT
    parse = parse_stdout(ProviderId.AGY_CLI, "")
    stderr = result.stderr.decode()
    found = classify(ProviderId.AGY_CLI, None, 15, "", stderr, parse, now_utc=NOW, stop=stop)
    assert found.reason is BrainReason.NOT_SIGNED_IN


def test_the_paste_prompt_with_no_line_end_stops_while_the_cli_waits() -> None:
    child = held(stderr=f"\x1b[1m  {PASTE}\x1b[0m".encode())
    result, holding, _ = drain_live(child, AGY_WATCH)
    assert (result.stop, holding) == (OutputStop.SIGN_IN_PROMPT, True)


@pytest.mark.parametrize(
    "stderr",
    [f"the docs say: {PROMPT}\n", "warning: slow network\n" * 50, ""],
    ids=["not-at-line-start", "other-lines", "empty"],
)
def test_text_that_is_no_prompt_runs_to_eof(stderr: str) -> None:
    result, _, _ = drain_live(Child(stdout=b"{}", stderr=stderr.encode()), AGY_WATCH)
    assert result == Drained(b"{}", stderr.encode(), None)


def test_a_profile_without_pinned_prompts_never_stops_on_one() -> None:
    result, _, _ = drain_live(Child(stderr=S11_STDERR.encode()), CLAUDE_WATCH)
    assert result == Drained(b"", S11_STDERR.encode(), None)


def prompt_texts() -> list[tuple[str, str]]:
    found = [
        (f"{path.parent.name}/{path.stem}", fixture_text(path, "stderr"))
        for provider in ("agy_cli", "claude_cli", "codex_cli", "grok_cli")
        for path in sorted((FIXTURES / provider).glob("*.json"))
    ]
    cells = [
        PROMPT,
        PASTE,
        f"Error: error: {PROMPT}",
        f"API error: {PASTE}",
        f"  \x1b[1m{PROMPT}\x1b[0m\r\nnext",
        f"first\r{PASTE}",
        f"first\r\n\r\n{PROMPT}",
        f"\x1b]8;;https://example.invalid\x07link\x1b]8;;\x07 {PROMPT}",
        f"the docs say: {PROMPT}",
        f"x{PASTE}",
        f"{' ' * 2000}{PROMPT}",
        f"{'w' * (PARTIAL_LINE_BYTES + 10)}\n{PASTE}",
        f"line\u2028{PROMPT}",
        "Authentication required",
    ]
    return found + [(f"cell{index}", text) for index, text in enumerate(cells)]


@pytest.mark.parametrize(("name", "text"), prompt_texts(), ids=[n for n, _ in prompt_texts()])
@pytest.mark.parametrize("step", [None, 1, 7], ids=["whole", "byte", "seven"])
def test_the_live_prompt_stop_agrees_with_l0_live_stop_reason(
    name: str, text: str, step: int | None
) -> None:
    del name
    expected = live_stop_reason(AGY_SPEC, text) is BrainReason.NOT_SIGNED_IN
    assert scan_prompt(AGY_WATCH, text, step=step) is expected
    assert scan_prompt(CLAUDE_WATCH, text, step=step) is False


def test_a_long_unfinished_line_is_read_when_it_ends() -> None:
    text = f"{' ' * PARTIAL_LINE_BYTES}{PROMPT}"
    data = text.encode()
    scan = LiveScan(AGY_WATCH)
    assert scan.prompt(data, len(data), eof=False) is False
    assert scan.prompt(data + b"\n", len(data) + 1, eof=False) is True
    assert scan_prompt(AGY_WATCH, text) is True


# --- the lockdown watch (M23 live side) -------------------------------------------------------


def test_m23_the_captured_lockdown_init_stops_the_drain_at_its_line() -> None:
    # claude s09 (CAPTURED): the init event lists Bash; L0 says LOCKDOWN_VIOLATION init_tool:Bash.
    text = fixture_text(FIXTURES / "claude_cli" / "s09-tool-enabled.json", "stdout")
    lines = text.splitlines(keepends=True)
    result, holding, descriptors = drain_live(held(stdout=text.encode()), CLAUDE_WATCH)
    assert result.lockdown
    assert result.stop is None
    assert holding, "the drain waited for EOF instead of stopping at the lockdown breach"
    assert result.stdout == "".join(lines[:2]).encode()
    assert all(closed(descriptor) for descriptor in descriptors)
    assert l0_claude(result.stdout.decode()) == (BrainReason.LOCKDOWN_VIOLATION, "init_tool:Bash")


@pytest.mark.parametrize(
    ("text", "detail"),
    [
        (claude_stream(used="Bash"), "tool_use:Bash"),
        (claude_stream(used="mcp__fs__read"), "tool_use:mcp__fs__read"),
        (claude_stream(tools=None), "init_unreported:tools"),
        (claude_stream(servers=({"name": "fs"},)), "mcp_server:fs"),
    ],
    ids=["tool-use", "mcp-tool-use", "init-unreported", "mcp-server"],
)
def test_m23_a_breach_stops_the_drain_and_the_kept_bytes_classify_as_lockdown(
    text: str, detail: str
) -> None:
    result, holding, _ = drain_live(held(stdout=text.encode()), CLAUDE_WATCH)
    assert (result.lockdown, result.stop, holding) == (True, None, True)
    assert result.stdout.endswith(b"\n")
    assert text.encode().startswith(result.stdout)
    assert l0_claude(result.stdout.decode()) == (BrainReason.LOCKDOWN_VIOLATION, detail)


def test_a_clean_stream_with_structured_output_runs_to_eof_unchanged() -> None:
    text = claude_stream()
    result, _, _ = drain_live(Child(stdout=text.encode(), stderr=b"warn\n"), CLAUDE_WATCH)
    assert result == Drained(text.encode(), b"warn\n", None)


def test_a_breaching_last_line_without_a_line_end_stops_at_eof() -> None:
    text = claude_stream(used="Bash").rstrip("\n")
    result, _, _ = drain_live(Child(stdout=text.encode()), CLAUDE_WATCH)
    assert result.lockdown
    assert l0_claude(result.stdout.decode())[0] is BrainReason.LOCKDOWN_VIOLATION


def test_the_frozen_status_row_is_not_watched_for_the_lockdown() -> None:
    text = claude_stream(used="Bash")
    watch = watch_for(CLAUDE, RunKind.STATUS.value)
    result, _, _ = drain_live(Child(stdout=text.encode()), watch)
    assert result == Drained(text.encode(), b"", None)


def lockdown_texts() -> list[tuple[str, str]]:
    corpus = [
        (path.stem, fixture_text(path, "stdout"))
        for path in sorted((FIXTURES / "claude_cli").glob("*.json"))
    ]
    return corpus + [(f"cell{index}", text) for index, text in enumerate(CLAUDE_CELLS)]


@pytest.mark.parametrize(("name", "text"), lockdown_texts(), ids=[n for n, _ in lockdown_texts()])
@pytest.mark.parametrize("step", [None, 1, 64], ids=["whole", "byte", "chunks"])
def test_the_live_lockdown_stop_agrees_with_l0_lockdown_fault(
    name: str, text: str, step: int | None
) -> None:
    del name
    expected = lockdown_fault(CLAUDE_SPEC, parse_stdout(ProviderId.CLAUDE_CLI, text))
    found = first_breach(text, step=step)
    assert (found is not None) is (expected is not None)
    if found is not None:
        kept = text.encode()[:found].decode()
        assert l0_claude(kept) == (BrainReason.LOCKDOWN_VIOLATION, expected)


# --- the drained record ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        (b"x\n", b"", OutputStop.OUTPUT_LIMIT, True),
        (b"", b"", None, True),
        (b"x\n", b"", None, 1),
        (b"", b"", OutputStop.CANCELLED, False),
        (b"", b"", "SIGN_IN_PROMPT", False),
    ],
    ids=["lockdown-and-cap", "lockdown-no-line", "flag-not-bool", "owner-stop", "stop-text"],
)
def test_a_drained_record_holds_one_stop_and_a_lockdown_keeps_its_line(
    fields: tuple[object, ...],
) -> None:
    with pytest.raises(DrainError):
        Drained(*fields)  # type: ignore[arg-type]
    assert sorted(DRAIN_STOPS) == [OutputStop.OUTPUT_LIMIT, OutputStop.SIGN_IN_PROMPT]
    assert Drained(b"", b"x", OutputStop.SIGN_IN_PROMPT).stop is OutputStop.SIGN_IN_PROMPT


def test_an_invalid_watch_refuses_the_drain_and_closes_both_ends() -> None:
    out_read, out_write = os.pipe()
    err_read, err_write = os.pipe()
    with pytest.raises(DrainError):
        asyncio.run(
            drain_owned_pipes(out_read, err_read, limits=LIMITS, watch="watch")  # type: ignore[arg-type]
        )
    assert closed(out_read)
    assert closed(err_read)
    os.close(out_write)
    os.close(err_write)


# --- the server holds the record to the watch -----------------------------------------------


AGY_CALL: Final = CallRun(
    "call1",
    "episode1",
    wire.CallKind.FINAL,
    "FINAL",
    "gemini-2.5-pro",
    CallBody("ROLE", "user", "brain.decision.v1", DECISION),
)


def serve(
    profile: LaunchProfile, call: CallRun, drained: Drained, stop: OutputStop | None = None
) -> tuple[bytes, list[int], BaseException | None, list[str]]:
    events: list[str] = []
    backend = ExecBackend(events)
    rendered = (
        None
        if call.kind in (RunKind.STATUS, RunKind.VERSION)
        else render_prompt(BoundCall(profile, call), CHARTER)
    )
    backend.result = ExecutedCall(rendered, drained, None, 15, stop, 1, 2)
    server = AttestServer(
        TABLE,
        SlotPool(TABLE),
        execution=cast("ExecutionPort", backend),
        attestation=Sink(events),
        frame_timeout_ms=2000,
    )
    data, fds, error = asyncio.run(exchange(server, profile, call))
    return data, fds, error, events


def refused(profile: LaunchProfile, call: CallRun, drained: Drained, stop: object = None) -> None:
    data, fds, error, events = serve(profile, call, drained, cast("OutputStop | None", stop))
    assert isinstance(error, ServiceRefusedError)
    assert (data, fds) == (b"", [])
    assert "attest" not in events


def test_a_lockdown_record_hands_over_the_bytes_up_to_the_breach_unattested() -> None:
    text = claude_stream(used="Bash")
    end = first_breach(text)
    assert end is not None
    kept = text.encode()[:end]
    data, fds, error, events = serve(CLAUDE, request(), Drained(kept, b"", None, lockdown=True))
    assert error is None
    assert "attest" not in events
    output = decode_output(unframe(data))
    assert (output.attested, output.stop, output.stdout_bytes) == (False, None, len(kept))
    stdout, _ = read_sealed(fds[0], output.stdout_bytes, output.stderr_bytes)
    os.close(fds[0])
    assert stdout == kept
    assert l0_claude(stdout.decode()) == (BrainReason.LOCKDOWN_VIOLATION, "tool_use:Bash")


@pytest.mark.parametrize(
    ("stdout", "stop"),
    [
        (claude_stream(used="Bash"), None),
        (claude_stream(tools=("StructuredOutput", "Bash")), None),
        (claude_stream(used="Bash"), OutputStop.OUTPUT_LIMIT),
    ],
    ids=["tool-use-at-eof", "init-at-eof", "tool-use-at-cap"],
)
def test_m23_a_record_whose_drain_skipped_the_lockdown_watch_is_refused(
    stdout: str, stop: OutputStop | None
) -> None:
    refused(CLAUDE, request(), Drained(stdout.encode(), b"", stop))


@pytest.mark.parametrize(
    ("call", "stdout"),
    [
        (request(), claude_stream(used="Bash")),
        (request(), claude_stream()),
        (request(RunKind.STATUS), claude_stream(used="Bash")),
    ],
    ids=["bytes-past-the-breach", "no-breach", "frozen-row"],
)
def test_a_lockdown_claim_the_bytes_do_not_bear_out_is_refused(call: CallRun, stdout: str) -> None:
    refused(CLAUDE, call, Drained(stdout.encode(), b"", None, lockdown=True))


def test_a_sign_in_record_is_answered_with_its_stop() -> None:
    drained = Drained(b"", S11_STDERR.encode(), OutputStop.SIGN_IN_PROMPT)
    data, fds, error, _ = serve(AGY, AGY_CALL, drained)
    assert error is None
    output = decode_output(unframe(data))
    os.close(fds[0])
    assert (output.stop, output.attested) == (OutputStop.SIGN_IN_PROMPT, False)


@pytest.mark.parametrize(
    ("profile", "call", "stderr", "drain_stop", "owner_stop"),
    [
        (AGY, AGY_CALL, S11_STDERR, None, None),
        (AGY, AGY_CALL, "warning: slow\n", OutputStop.SIGN_IN_PROMPT, None),
        (CLAUDE, request(), S11_STDERR, OutputStop.SIGN_IN_PROMPT, None),
        (AGY, AGY_CALL, "", None, OutputStop.SIGN_IN_PROMPT),
        (AGY, AGY_CALL, "", None, OutputStop.OUTPUT_LIMIT),
    ],
    ids=["prompt-at-eof", "no-prompt", "no-pinned-prompts", "owner-sign-in", "owner-cap"],
)
def test_a_sign_in_record_the_watch_does_not_bear_out_is_refused(
    profile: LaunchProfile,
    call: CallRun,
    stderr: str,
    drain_stop: OutputStop | None,
    owner_stop: OutputStop | None,
) -> None:
    refused(profile, call, Drained(b"", stderr.encode(), drain_stop), owner_stop)


def test_a_record_the_owner_stopped_itself_is_not_judged_by_the_watch() -> None:
    drained = Drained(b"", S11_STDERR.encode(), None)
    data, fds, error, _ = serve(AGY, AGY_CALL, drained, OutputStop.TIMEOUT)
    assert error is None
    assert decode_output(unframe(data)).stop is OutputStop.TIMEOUT
    os.close(fds[0])
