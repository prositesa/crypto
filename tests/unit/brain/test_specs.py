"""The pinned provider specs of Claude, Gemini and ChatGPT (brain plan tasks B5 and B13).

Every table here is typed in from the brain plan and the O2 captures, never read back from
``trader_domain.brain_specs``: a flag that appears or disappears, an environment name that moves
into or out of the forbidden set, a pin, a sign-in host or an error text that changes its reason
fails here. The ChatGPT tables of task B13's Codex slice are typed in by
``test_specs_codex.py``; this file keeps the shared invariants.
"""

import dataclasses
import hashlib
import json
import re
import tomllib
from pathlib import Path
from typing import Final

import pytest

from tests.architecture.rules.scope import _PROVIDER_HOST, _URL
from trader_domain.brain_catalog import TERMS_REGISTER, ProviderId
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_specs import (
    AGY_SPEC,
    BASE_ENV,
    CLAUDE_SPEC,
    CODEX_SPEC,
    DECIDERS_PROFILE_SHA256,
    DECIDERS_SUBSET_SHA256,
    GROK_SPEC,
    MAX_ARG_BYTES,
    SPECS,
    IoMode,
    LoginKind,
    OutputKind,
    PromptVia,
    Provenance,
    ProviderSpec,
    StatusParser,
    SystemVia,
    bin_dir,
    binary_path,
    env_name_forbidden,
    model_accepted,
    paste_code_accepted,
    render_argv,
    render_env,
    render_template,
    spec_of,
)
from trader_domain.brain_wire import BrainReason

CLAUDE_ARGV: Final = (
    "-p", "--json-schema", "{schema_json}", "--output-format", "stream-json", "--verbose",
    "--model", "{model}", "--system-prompt-file", "{system_file}", "--tools", "",
    "--disallowedTools", "mcp__*", "--strict-mcp-config", "--settings",
    '{"disableAllHooks":true,"disableClaudeAiConnectors":true}', "--permission-mode", "dontAsk",
    "--permission-prompts", "none", "--no-session-persistence", "--disable-slash-commands",
    "--max-turns", "2",
)  # fmt: skip
AGY_ARGV: Final = (
    "-p", "{prompt}", "--output-format", "json", "--json-schema", "{schema_file}", "--model",
    "{model}", "--print-timeout", "{print_timeout}",
)  # fmt: skip
# Brain plan 5.2, C14, C17 and B6 "Must NOT": none of these ever reaches a CLI.
NEVER_FLAGS: Final = frozenset(
    {
        "--bare", "--restricted", "setup-token", "--console", "--sandbox", "--yolo",
        "--dangerously-skip-permissions", "--continue", "-c", "--resume", "--conversation",
        "--remote-control", "--mode",
    }
)  # fmt: skip
BASE: Final = (
    ("PATH", "/data/bin/{provider}/{version}/bin:/usr/bin:/bin"),
    ("HOME", "{home}"),
    ("LANG", "C.UTF-8"),
    ("LC_ALL", "C.UTF-8"),
    ("TZ", "UTC"),
    ("TERM", "dumb"),
    ("NO_COLOR", "1"),
    ("TMPDIR", "{tmp}"),
)
CLAUDE_ENV: Final = (
    ("CLAUDE_CONFIG_DIR", "{home}/.claude"),
    ("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1"),
    ("DISABLE_AUTOUPDATER", "1"),
    ("ENABLE_CLAUDEAI_MCP_SERVERS", "false"),
    ("CLAUDE_CODE_MAX_RETRIES", "2"),
    ("API_TIMEOUT_MS", "{api_timeout_ms}"),
)
AGY_ENV: Final = (("AGY_CLI_DISABLE_AUTO_UPDATE", "1"),)
# Brain plan 5.2 "Forbidden env names", each wildcard with examples.
FORBIDDEN: Final = (
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL",
    "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_ORG_ID", "CODEX_API_KEY", "XAI_API_KEY",
    "GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS", "GH_TOKEN",
    "GITHUB_TOKEN", "COPILOT_GITHUB_TOKEN", "MISTRAL_API_KEY", "DEEPSEEK_API_KEY",
    "MOONSHOT_API_KEY", "KIMI_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy",
    "https_proxy", "all_proxy", "NODE_OPTIONS", "LD_PRELOAD", "LD_LIBRARY_PATH", "PYTHONPATH",
    "SSH_AUTH_SOCK", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR",
    "TRADER_VAULT_KEY", "TRADER_VAULT_KEY_FILE", "SOME_VENDOR_API_KEY", "X_AUTH_TOKEN",
    "Y_OAUTH_TOKEN", "anthropic_api_key",
)  # fmt: skip
ALLOWED: Final = (
    "PATH", "HOME", "LANG", "LC_ALL", "TZ", "TERM", "NO_COLOR", "TMPDIR", "CLAUDE_CONFIG_DIR",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "DISABLE_AUTOUPDATER",
    "ENABLE_CLAUDEAI_MCP_SERVERS", "CLAUDE_CODE_MAX_RETRIES", "API_TIMEOUT_MS",
    "AGY_CLI_DISABLE_AUTO_UPDATE", "CODEX_HOME", "KEYBOARD_LAYOUT",
)  # fmt: skip
_DOT: Final = "·"
# (a line the row must match, reason, evidence, resets) of each anchored text, in table order.
CLAUDE_TEXTS: Final = (
    (f"You've hit your session limit {_DOT} resets 3:45pm", BrainReason.QUOTA_EXHAUSTED,
     Provenance.DOC, True),
    (f"You've hit your weekly limit {_DOT} resets Mon 12:00am", BrainReason.QUOTA_EXHAUSTED,
     Provenance.UNVERIFIED, True),
    ("Server is temporarily limiting requests (not your usage limit)",
     BrainReason.SERVER_THROTTLED, Provenance.DOC, False),
    (f"Not logged in {_DOT} Please run /login", BrainReason.NOT_SIGNED_IN, Provenance.CAPTURED,
     False),
    (f"Login expired {_DOT} Please run /login", BrainReason.NOT_SIGNED_IN, Provenance.DOC, False),
    ("Credit balance is too low", BrainReason.QUOTA_EXHAUSTED, Provenance.DOC, False),
)  # fmt: skip
AGY_TEXTS: Final = (
    ("Authentication required. Please visit the URL to log in:", BrainReason.NOT_SIGNED_IN,
     Provenance.CAPTURED, False),
    ("authentication failed or timed out", BrainReason.NOT_SIGNED_IN, Provenance.CAPTURED, False),
)  # fmt: skip


def test_the_runner_can_call_the_delivered_providers_now_and_nothing_else() -> None:
    assert set(SPECS) == {
        ProviderId.CLAUDE_CLI,
        ProviderId.AGY_CLI,
        ProviderId.CODEX_CLI,
        ProviderId.GROK_CLI,
    }
    assert SPECS[ProviderId.CLAUDE_CLI] is CLAUDE_SPEC
    assert SPECS[ProviderId.AGY_CLI] is AGY_SPEC
    assert SPECS[ProviderId.CODEX_CLI] is CODEX_SPEC
    assert SPECS[ProviderId.GROK_CLI] is GROK_SPEC
    for provider, spec in SPECS.items():
        assert spec.provider is provider
        assert spec_of(provider) is spec
    with pytest.raises(ValueError, match="no provider spec for copilot_cli"):
        spec_of(ProviderId.COPILOT_CLI)


def test_the_specs_are_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        CLAUDE_SPEC.version_pin = "2.1.300"  # type: ignore[misc]


def test_the_pins_are_the_approved_versions_and_no_tree_is_accepted_yet() -> None:
    """readme row "AI tool downloads approved (2026-10-15)"; C16: 2.1.292, never 2.1.300."""
    assert CLAUDE_SPEC.version_pin == "2.1.292"
    assert AGY_SPEC.version_pin == "1.3.5"
    assert CLAUDE_SPEC.tree_sha256 is None
    assert AGY_SPEC.tree_sha256 is None
    assert CLAUDE_SPEC.version_argv == AGY_SPEC.version_argv == ("--version",)


def test_the_binaries_are_started_by_their_absolute_pinned_path() -> None:
    assert bin_dir(CLAUDE_SPEC) == "/data/bin/claude_cli/2.1.292/bin"
    assert binary_path(CLAUDE_SPEC) == "/data/bin/claude_cli/2.1.292/bin/claude"
    assert binary_path(AGY_SPEC) == "/data/bin/agy_cli/1.3.5/bin/agy"


def test_the_claude_argument_template_is_the_captured_production_flag_set() -> None:
    assert CLAUDE_SPEC.argv_template == CLAUDE_ARGV
    index = CLAUDE_ARGV.index("--tools")
    assert CLAUDE_ARGV[index + 1] == ""
    assert CLAUDE_ARGV[CLAUDE_ARGV.index("--disallowedTools") + 1] == "mcp__*"
    assert CLAUDE_ARGV[CLAUDE_ARGV.index("--max-turns") + 1] == "2"


def test_the_agy_argument_template_never_asks_for_a_sandbox() -> None:
    assert AGY_SPEC.argv_template == AGY_ARGV


@pytest.mark.parametrize("spec", [CLAUDE_SPEC, AGY_SPEC], ids=lambda spec: spec.provider.value)
def test_no_spec_passes_a_forbidden_flag(spec: ProviderSpec) -> None:
    tokens = {*spec.argv_template, *spec.login_argv, *(spec.status_argv or ())}
    assert not tokens & NEVER_FLAGS
    assert not any("setup-token" in token for token in tokens)


def test_how_the_prompt_and_the_answer_travel() -> None:
    assert (CLAUDE_SPEC.prompt_via, CLAUDE_SPEC.system_via) == (PromptVia.STDIN, SystemVia.FILE)
    assert (AGY_SPEC.prompt_via, AGY_SPEC.system_via) == (PromptVia.ARGV, SystemVia.PROMPT)
    assert CLAUDE_SPEC.prompt_max_bytes == 96 * 1024
    assert AGY_SPEC.prompt_max_bytes == MAX_ARG_BYTES == 32 * 4096 - 1
    assert CLAUDE_SPEC.io_mode is AGY_SPEC.io_mode is IoMode.PIPE
    assert CLAUDE_SPEC.output_kind is OutputKind.CLAUDE_STREAM_JSON
    assert AGY_SPEC.output_kind is OutputKind.AGY_JSON_ENVELOPE
    assert CLAUDE_SPEC.schema_mode is AGY_SPEC.schema_mode is SchemaMode.NATIVE


def test_render_argv_replaces_whole_tokens_only() -> None:
    values = {
        "schema_json": '{"type":"object"}',
        "model": "sonnet",
        "system_file": "/home/ai/claude_cli/run/x/in/system.txt",
    }
    argv = render_argv(CLAUDE_SPEC, values)
    assert argv[2] == '{"type":"object"}'
    assert argv[7] == "sonnet"
    assert argv[9] == "/home/ai/claude_cli/run/x/in/system.txt"
    assert '{"disableAllHooks":true,"disableClaudeAiConnectors":true}' in argv
    assert len(argv) == len(CLAUDE_ARGV)
    prompt = render_argv(
        AGY_SPEC,
        {
            "prompt": "two words\nand a line",
            "schema_file": "s",
            "model": "m",
            "print_timeout": "1s",
        },
    )
    assert prompt[1] == "two words\nand a line"


def test_render_argv_refuses_a_missing_an_unused_or_a_nul_value() -> None:
    values = {"schema_json": "{}", "model": "sonnet", "system_file": "f"}
    with pytest.raises(ValueError, match="no value for the placeholder"):
        render_argv(CLAUDE_SPEC, {"schema_json": "{}", "model": "sonnet"})
    with pytest.raises(ValueError, match="does not have"):
        render_argv(CLAUDE_SPEC, {**values, "prompt": "x"})
    with pytest.raises(ValueError, match="NUL"):
        render_argv(CLAUDE_SPEC, {**values, "model": "son\x00net"})


def test_the_child_environment_is_built_from_constants() -> None:
    assert BASE_ENV == BASE
    assert CLAUDE_SPEC.env_required == CLAUDE_ENV
    assert AGY_SPEC.env_required == AGY_ENV
    assert CLAUDE_SPEC.autoupdate_env == ("DISABLE_AUTOUPDATER", "1")
    assert AGY_SPEC.autoupdate_env == ("AGY_CLI_DISABLE_AUTO_UPDATE", "1")
    for spec in SPECS.values():
        if spec.autoupdate_env is not None:
            # codex switches its update check off in the argv instead (O2 case4, CAPTURED)
            assert spec.autoupdate_env in spec.env_required


def test_render_env_gives_the_whole_claude_environment() -> None:
    values = {
        "home": "/home/ai/claude_cli/accounts/acc_X/home",
        "tmp": "/r/tmp",
        "api_timeout_ms": "140000",
    }
    env = dict(render_env(CLAUDE_SPEC, values))
    assert env == {
        "PATH": "/data/bin/claude_cli/2.1.292/bin:/usr/bin:/bin",
        "HOME": "/home/ai/claude_cli/accounts/acc_X/home",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TZ": "UTC",
        "TERM": "dumb",
        "NO_COLOR": "1",
        "TMPDIR": "/r/tmp",
        "CLAUDE_CONFIG_DIR": "/home/ai/claude_cli/accounts/acc_X/home/.claude",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_AUTOUPDATER": "1",
        "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
        "CLAUDE_CODE_MAX_RETRIES": "2",
        "API_TIMEOUT_MS": "140000",
    }


def test_render_env_refuses_a_missing_value_an_override_and_a_forbidden_name() -> None:
    with pytest.raises(ValueError, match="no value"):
        render_env(AGY_SPEC, {"home": "/h"})
    with pytest.raises(ValueError, match="come from the spec"):
        render_env(AGY_SPEC, {"home": "/h", "tmp": "/t", "version": "9.9.9"})
    leaky = dataclasses.replace(AGY_SPEC, env_required=(("GEMINI_API_KEY", "x"),))
    with pytest.raises(ValueError, match="forbidden environment names"):
        render_env(leaky, {"home": "/h", "tmp": "/t"})
    twice = dataclasses.replace(AGY_SPEC, env_required=(("TZ", "UTC"),))
    with pytest.raises(ValueError, match="occurs twice"):
        render_env(twice, {"home": "/h", "tmp": "/t"})
    assert render_template("{home}/.claude", {"home": "/h"}) == "/h/.claude"


@pytest.mark.parametrize("name", FORBIDDEN)
def test_every_name_of_the_plan_is_forbidden_in_a_child(name: str) -> None:
    assert env_name_forbidden(name)


@pytest.mark.parametrize("name", ALLOWED)
def test_the_names_a_child_needs_are_not_forbidden(name: str) -> None:
    assert not env_name_forbidden(name)


def test_no_spec_requires_a_forbidden_name() -> None:
    for spec in SPECS.values():
        for name, _ in (*BASE_ENV, *spec.env_required):
            assert not env_name_forbidden(name), (spec.provider, name)


def test_status_sign_in_and_sign_out_commands() -> None:
    assert CLAUDE_SPEC.status_argv == ("auth", "status")
    assert CLAUDE_SPEC.status_parser is StatusParser.CLAUDE_AUTH_STATUS_JSON
    assert AGY_SPEC.status_argv is None
    assert AGY_SPEC.status_parser is StatusParser.NONE
    assert CLAUDE_SPEC.login_argv == ("auth", "login")
    assert AGY_SPEC.login_argv == ()
    assert CLAUDE_SPEC.login_kind is AGY_SPEC.login_kind is LoginKind.PASTE_CODE
    assert CLAUDE_SPEC.logout_argv == ("auth", "logout")
    assert (AGY_SPEC.logout_argv, AGY_SPEC.logout_menu_key) == (None, "/logout")
    assert CLAUDE_SPEC.menu_keys == AGY_SPEC.menu_keys == ()


def test_the_sign_in_hosts_are_exact_names_that_need_no_scope_grant() -> None:
    """Brain plan B5: a host matching scope.py's _PROVIDER_HOST would need a SCOPE-URL row; the
    Claude and Gemini hosts do not match, and no spec holds a URL literal."""
    assert CLAUDE_SPEC.login_url_hosts == frozenset({"claude.ai", "claude.com"})
    assert AGY_SPEC.login_url_hosts == frozenset({"accounts.google.com"})
    for spec in SPECS.values():
        for host in spec.login_url_hosts:
            assert host == host.lower()
            assert re.fullmatch(r"[a-z0-9.-]+", host)
            assert _PROVIDER_HOST.search(host) is None
            assert _URL.search(host) is None


def test_the_sign_in_prompts_and_the_live_stop() -> None:
    assert CLAUDE_SPEC.paste_prompts == ("Paste code here if prompted",)
    assert AGY_SPEC.paste_prompts == ("Or, paste the authorization code here",)
    assert CLAUDE_SPEC.sign_in_prompts == ()
    assert len(AGY_SPEC.sign_in_prompts) == 2
    assert CLAUDE_SPEC.success_detector == "Login successful"
    assert AGY_SPEC.success_detector is None


@pytest.mark.parametrize(
    ("spec", "model", "accepted"),
    [
        (CLAUDE_SPEC, "sonnet", True),
        (CLAUDE_SPEC, "opus", True),
        (CLAUDE_SPEC, "claude-sonnet-5-5", True),
        (CLAUDE_SPEC, "claude-opus-4-1-20250805", True),
        (CLAUDE_SPEC, "gpt-5", False),
        (CLAUDE_SPEC, "gemini-3-pro", False),
        (CLAUDE_SPEC, "claude sonnet", False),
        (CLAUDE_SPEC, "", False),
        (CLAUDE_SPEC, "claude-../../etc", False),
        (AGY_SPEC, "gemini-3-pro", True),
        (AGY_SPEC, "gemini-2.5-flash", True),
        (AGY_SPEC, "claude-sonnet-5-5", False),
        (AGY_SPEC, "gpt-oss-120b", False),
        (AGY_SPEC, "Gemini-3", False),
    ],
)
def test_the_model_grammar_keeps_each_provider_on_its_family(
    spec: ProviderSpec, model: str, accepted: bool
) -> None:
    assert model_accepted(spec, model) is accepted


@pytest.mark.parametrize(
    ("spec", "model"),
    [
        (CLAUDE_SPEC, "sonnet-evil"),
        (CLAUDE_SPEC, "opus\n"),
        (CLAUDE_SPEC, "claude-sonnet-5-5 --tools Bash"),
        (CLAUDE_SPEC, "haiku;x"),
        (CLAUDE_SPEC, "sonnet "),
        (AGY_SPEC, "gemini-3-pro --sandbox"),
        (AGY_SPEC, "gemini-3-pro\n"),
        (AGY_SPEC, "gemini-3-pro;x"),
    ],
)
def test_a_model_id_is_matched_whole(spec: ProviderSpec, model: str) -> None:
    """A valid prefix followed by anything else is refused (MODEL_REJECTED before any process)."""
    assert not model_accepted(spec, model)


def test_a_pasted_code_is_8_to_2048_printable_ascii_characters() -> None:
    assert paste_code_accepted(CLAUDE_SPEC, "a" * 8)
    assert paste_code_accepted(CLAUDE_SPEC, "A1!~" * 512)
    assert not paste_code_accepted(CLAUDE_SPEC, "a" * 7)
    assert not paste_code_accepted(CLAUDE_SPEC, "a" * 2049)
    assert not paste_code_accepted(CLAUDE_SPEC, "abcd efgh")
    assert not paste_code_accepted(CLAUDE_SPEC, "abcdefg\n")
    device = dataclasses.replace(AGY_SPEC, login_kind=LoginKind.DEVICE_CODE)
    assert not paste_code_accepted(device, "abcdefgh")


def _rows(spec: ProviderSpec) -> list[tuple[str, BrainReason, Provenance, bool]]:
    texts = spec.error_texts
    return [(row.pattern, row.reason, row.provenance, row.resets) for row in texts]


@pytest.mark.parametrize(
    ("spec", "expected"),
    [(CLAUDE_SPEC, CLAUDE_TEXTS), (AGY_SPEC, AGY_TEXTS)],
    ids=["claude", "agy"],
)
def test_the_anchored_texts_and_their_reasons(
    spec: ProviderSpec, expected: tuple[tuple[str, BrainReason, Provenance, bool], ...]
) -> None:
    """A server throttle is never a QUOTA (mutation M31); each row compiles and says its source."""
    rows = _rows(spec)
    assert len(rows) == len(expected)
    for (pattern, reason, evidence, resets), (line, want, kind, want_resets) in zip(
        rows, expected, strict=True
    ):
        assert re.match(pattern, line), pattern
        assert (reason, evidence, resets) == (want, kind, want_resets)
    for row in spec.error_texts:
        re.compile(row.pattern)
        assert row.source
        assert not row.resets or row.reason is BrainReason.QUOTA_EXHAUSTED


def test_the_lockdown_tools() -> None:
    assert CLAUDE_SPEC.lockdown_tools == frozenset({"StructuredOutput"})
    assert CLAUDE_SPEC.lockdown_init_required
    assert AGY_SPEC.lockdown_tools == frozenset()
    assert not AGY_SPEC.lockdown_init_required


def test_what_is_still_unverified_is_named_with_the_step_that_settles_it() -> None:
    for spec in SPECS.values():
        assert spec.unverified
        assert all(re.search(r"\(B\d+", item) or "O2" in item for item in spec.unverified)
    assert any("login_url_hosts" in item for item in CLAUDE_SPEC.unverified)
    assert any("tree_sha256" in item for item in AGY_SPEC.unverified)


AGY_TELEMETRY_UNVERIFIED: Final = (
    "telemetry: settings.json enableTelemetry is ignored by the current schema; no working "
    "off-switch is proven for the pinned version (B10 egress allow-list; B12 capture)"
)
AGY_AUTO_UPDATE_UNVERIFIED: Final = (
    "auto-update: AGY_CLI_DISABLE_AUTO_UPDATE is not proven for the pinned version (B12 capture: "
    "tree digest unchanged and no executable under the account home after the canary)"
)


def test_agy_telemetry_and_auto_update_switches_stay_unverified() -> None:
    """P78-2 D4: no record claims agy telemetry or self-update is off before a capture proves it.

    The telemetry row agrees with the terms register's re-check note for every Gemini plan (the
    settings schema ignores ``enableTelemetry``); the auto-update row names the environment switch
    the spec sets. Both rows are B5 metadata, outside the AMENDMENT 6 execution subset, so the two
    decider pins below stay as they are.
    """
    assert AGY_SPEC.unverified[-2:] == (AGY_TELEMETRY_UNVERIFIED, AGY_AUTO_UPDATE_UNVERIFIED)
    notes = {
        record.recheck_note for record in TERMS_REGISTER if record.provider is AGY_SPEC.provider
    }
    assert len(notes) == 1
    (note,) = notes
    assert "ignores enableTelemetry" in note
    assert "enableTelemetry is ignored" in AGY_TELEMETRY_UNVERIFIED
    assert AGY_SPEC.autoupdate_env == ("AGY_CLI_DISABLE_AUTO_UPDATE", "1")
    assert AGY_SPEC.autoupdate_env[0] in AGY_AUTO_UPDATE_UNVERIFIED
    assert not any("telemetry" in item for item in CLAUDE_SPEC.unverified)


# AMENDMENT 6 checks the static mirror here; L0 never opens or imports SAFE_BOX.
DECIDERS_DATA: Final = Path(__file__).parents[3] / "src/trader_safebox/attestd/data/deciders.toml"
DECIDERS_FIELDS: Final = (
    "binary",
    "version",
    "tree_sha256",
    "argv",
    "env",
    "prompt_via",
    "system_via",
    "model_pattern",
)


def _decider_subset() -> dict[str, object]:
    data = tomllib.loads(DECIDERS_DATA.read_text(encoding="utf-8"))
    profiles: dict[str, dict[str, object]] = {}
    for row in data["profiles"]:
        selected = {key: row[key] for key in DECIDERS_FIELDS}
        if selected["tree_sha256"] == "":
            selected["tree_sha256"] = None
        profiles[row["provider"]] = selected
    return {"format": 1, "profiles": profiles}


def _b5_subset() -> dict[str, object]:
    return {
        "format": 1,
        "profiles": {
            provider.value: {
                "binary": binary_path(spec),
                "version": spec.version_pin,
                "tree_sha256": spec.tree_sha256,
                "argv": list(spec.argv_template),
                "env": [list(pair) for pair in BASE_ENV + spec.env_required],
                "prompt_via": spec.prompt_via.value,
                "system_via": spec.system_via.value,
                "model_pattern": spec.model_regex,
            }
            for provider, spec in SPECS.items()
        },
    }


def _subset_bytes(subset: dict[str, object]) -> bytes:
    return (
        json.dumps(subset, sort_keys=True, ensure_ascii=True, separators=(",", ":")) + "\n"
    ).encode("ascii")


def test_the_authoritative_decider_profile_bytes_are_pinned() -> None:
    assert DECIDERS_PROFILE_SHA256 == (
        "4247de082cebed51588f1a4b3b56d7f93d941e92f0b75e14deaf0a13a047fab8"
    )
    assert hashlib.sha256(DECIDERS_DATA.read_bytes()).hexdigest() == DECIDERS_PROFILE_SHA256


def test_every_b5_execution_field_is_an_exact_subset_of_the_frozen_profile() -> None:
    assert {provider.value for provider in SPECS} == {
        "claude_cli",
        "agy_cli",
        "codex_cli",
        "grok_cli",
    }
    assert _b5_subset() == _decider_subset()


def test_the_canonical_execution_subset_is_pinned_independently() -> None:
    assert DECIDERS_SUBSET_SHA256 == (
        "70c2f09de2a2cffadc893487580b8176322d4689b5cadc03732109a47c3bb88b"
    )
    assert hashlib.sha256(_subset_bytes(_decider_subset())).hexdigest() == DECIDERS_SUBSET_SHA256
    assert hashlib.sha256(_subset_bytes(_b5_subset())).hexdigest() == DECIDERS_SUBSET_SHA256
