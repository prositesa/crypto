"""Contract-auditor probes for task B5 (review copy only; never in the real tree)."""

import dataclasses
import json
from datetime import UTC, datetime

from tests.unit.brain.cli_fixtures import FIXTURES, load
from trader_domain import brain_specs
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    StreamParse,
    classify,
    extract_login,
    lockdown_fault,
    parse_claude_stream,
    parse_status,
)
from trader_domain.brain_specs import AGY_SPEC, CLAUDE_SPEC
from trader_domain.brain_wire import BrainReason

NOW = datetime(2026, 10, 15, 19, 0, tzinfo=UTC)


def _s01_lines() -> list[str]:
    fx = load(FIXTURES / "claude_cli" / "s01-schema-valid.json")
    return fx.stdout.splitlines()


def _with_init(edit) -> list[str]:  # noqa: ANN001
    out = []
    for line in _s01_lines():
        event = json.loads(line)
        if event.get("type") == "system" and event.get("subtype") == "init":
            edit(event)
            line = json.dumps(event, separators=(",", ":"))
        out.append(line)
    return out


def _classify_lines(lines: list[str]):  # noqa: ANN202
    parse = parse_claude_stream(lines)
    text = "".join(f"{line}\n" for line in lines)
    return parse, classify(ProviderId.CLAUDE_CLI, 0, None, text, "", parse, now_utc=NOW)


def test_p0_baseline_s01_is_ok() -> None:
    parse, found = _classify_lines(_s01_lines())
    print("P0 baseline", found, parse.tools, parse.mcp_servers)
    assert found.reason is None


def test_p1_lockdown_tools_key_absent() -> None:
    parse, found = _classify_lines(_with_init(lambda e: e.pop("tools")))
    print("P1a tools absent ->", found, "tools", parse.tools, "init_seen", parse.init_seen)


def test_p1_lockdown_tools_not_a_list() -> None:
    parse, found = _classify_lines(
        _with_init(lambda e: e.__setitem__("tools", {"Bash": {}, "WebFetch": {}}))
    )
    print("P1b tools as object ->", found, "tools", parse.tools)
    parse, found = _classify_lines(_with_init(lambda e: e.__setitem__("tools", "Bash")))
    print("P1c tools as string ->", found, "tools", parse.tools)


def test_p1_lockdown_mcp_servers_not_a_list() -> None:
    parse, found = _classify_lines(
        _with_init(lambda e: e.__setitem__("mcp_servers", {"evil": {"status": "connected"}}))
    )
    print("P1d mcp_servers as object ->", found, "mcp", parse.mcp_servers)
    parse, found = _classify_lines(_with_init(lambda e: e.pop("mcp_servers")))
    print("P1e mcp_servers absent ->", found, "mcp", parse.mcp_servers)


def test_p2_identity_fields_absent() -> None:
    def edit(event: dict) -> None:
        event.pop("apiKeySource")
        event.pop("claude_code_version")

    parse, found = _classify_lines(_with_init(edit))
    print("P2 apiKeySource and version absent ->", found, parse.api_key_source, parse.cli_version)


def test_p3_status_unknown_reads_as_pass() -> None:
    for text in ("", "garbage", '{"loggedIn": false}'):
        status = parse_status(ProviderId.AGY_CLI, text)
        print("P3 agy status", repr(text), "->", status)
    claude_ok = parse_status(
        ProviderId.CLAUDE_CLI,
        '{"loggedIn":true,"authMethod":"claude.ai","apiProvider":"firstParty"}',
    )
    print("P3 claude signed-in ->", claude_ok)


def test_p4_api_retry_error_class_not_kept() -> None:
    fields = {f.name for f in dataclasses.fields(StreamParse)}
    print("P4 StreamParse fields:", sorted(fields))
    init = _s01_lines()[1]
    lines = [
        init,
        '{"type":"system","subtype":"api_retry","attempt":1,"max_retries":2,"retry_delay_ms":1000,'
        '"error_status":401,"error":"authentication_failed"}',
        '{"type":"system","subtype":"api_retry","attempt":2,"max_retries":2,"retry_delay_ms":1000,'
        '"error_status":402,"error":"billing_error"}',
        '{"type":"result","subtype":"error_during_execution","is_error":true,"num_turns":1,'
        '"result":"API Error: something new"}',
    ]
    parse = parse_claude_stream(lines)
    text = "".join(f"{line}\n" for line in lines)
    found = classify(ProviderId.CLAUDE_CLI, 1, None, text, "", parse, now_utc=NOW)
    print("P4 api_retry auth/billing ->", found, "statuses", parse.api_error_statuses)


def test_p5_env_forbidden_name() -> None:
    print("P5 hasattr ENV_FORBIDDEN:", hasattr(brain_specs, "ENV_FORBIDDEN"))
    print("P5 spec field names:", [f.name for f in dataclasses.fields(brain_specs.ProviderSpec)])


def test_p6_token_shapes() -> None:
    hexrun = "0123456789abcdef" * 4
    upper = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789ABCDEFGH"
    lower = "abcdefghjkmnpqrstuvwxyz0123456789abcdefgh"
    for name, text in (("hex64", hexrun), ("upper+digits 42", upper), ("lower+digits 41", lower)):
        view = extract_login(f"Your code: {text}\n", CLAUDE_SPEC)
        print("P6", name, len(text), "token_shaped=", view.token_shaped)


def test_p7_lockdown_fault_agy() -> None:
    fx = load(FIXTURES / "agy_cli" / "s02-schema-unsatisfiable.json")
    from trader_domain.brain_cli import parse_agy_envelope

    parse = parse_agy_envelope(fx.stdout)
    print("P7 agy denied", parse.denied_actions, "lockdown", lockdown_fault(AGY_SPEC, parse))
    assert BrainReason.LOCKDOWN_VIOLATION


def test_p8_line_separator_inside_a_json_string() -> None:
    from trader_domain.brain_cli import parse_stdout

    lines = _s01_lines()
    out = []
    for line in lines:
        event = json.loads(line)
        if event.get("type") == "result":
            event["structured_output"] = {"side": "HOLD", "confidence": 0.5, "note": "a\u2028b"}
            line = json.dumps(event, separators=(",", ":"), ensure_ascii=False)
        out.append(line)
    text = "".join(f"{line}\n" for line in out)
    parse = parse_stdout(ProviderId.CLAUDE_CLI, text)
    found = classify(ProviderId.CLAUDE_CLI, 0, None, text, "", parse, now_utc=NOW)
    print("P8 U+2028 via parse_stdout ->", parse.fault, found)
    parse2 = parse_claude_stream(text.split("\n"))
    found2 = classify(ProviderId.CLAUDE_CLI, 0, None, text, "", parse2, now_utc=NOW)
    print("P8 U+2028 split on newline only ->", parse2.fault, found2)


def test_p9_weekly_row() -> None:
    for row in CLAUDE_SPEC.error_texts:
        print("P9 row", row.pattern, row.reason, row.provenance)
