"""The pinned provider spec of Grok (grok_cli; brain plan wave 2.2, task B13, Grok slice).

Every table here is typed in from the brain plan, the ai-tools runbook and the O2 grok captures
(2026-10-15: status/models, success envelope 02/02b/02c, schema conflict 03a, the unsatisfiable
hang 03b, invalid flag 04 and invalid value 04b, versions 05/05b/05c; 2026-10-24: the signed-out
status text s11), never read back from ``trader_domain.brain_specs``.
"""

import dataclasses
import re
from typing import Final

import pytest

from trader.config.keys import PROVIDER_ENABLED_KEYS
from trader.config.registry import Key
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import parse_status, version_of, version_reason
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_specs import (
    BASE_ENV,
    GROK_SPEC,
    MAX_ARG_BYTES,
    SPECS,
    IoMode,
    LoginKind,
    OutputKind,
    PromptVia,
    Provenance,
    StatusParser,
    SystemVia,
    model_accepted,
    render_argv,
    render_env,
    spec_of,
)
from trader_domain.brain_wire import BrainReason

# O2 finding 7's recommendation derives from 02c (CAPTURED 2026-10-15), omitting the inactive
# write_file entry and capture-only --debug-file. This is an independent recommended-argv pin.
GROK_ARGV: Final = (
    "--no-auto-update", "--cwd", "{cwd}", "-p", "{prompt}", "--output-format", "json",
    "--json-schema", "{schema_json}", "-m", "{model}", "--max-turns", "1",
    "--disable-web-search", "--no-subagents", "--no-plan", "--tools", "todo_write",
    "--disallowed-tools",
    "run_terminal_cmd,grep,read_file,search_replace,list_dir,web_search,web_fetch,todo_write,task,Agent",
)  # fmt: skip
GROK_DENYLIST: Final = (
    "run_terminal_cmd,grep,read_file,search_replace,list_dir,"
    "web_search,web_fetch,todo_write,task,Agent"
)
# ai-tools plan: "sandbox flags are never passed" for grok (Landlock needs kernel >= 5.13); the
# B6 must-NOT list applies too.
GROK_NEVER: Final = frozenset(
    {
        "--sandbox", "--bare", "--restricted", "setup-token", "--console", "--yolo",
        "--dangerously-skip-permissions", "--continue", "--resume", "--conversation",
        "--remote-control", "--mode",
    }
)  # fmt: skip
GROK_ENV: Final = (("GROK_DISABLE_AUTOUPDATER", "1"), ("GROK_MEMORY", "0"))


def test_the_spec_is_registered_and_frozen() -> None:
    assert spec_of(ProviderId.GROK_CLI) is SPECS[ProviderId.GROK_CLI] is GROK_SPEC
    with pytest.raises(dataclasses.FrozenInstanceError):
        GROK_SPEC.version_pin = "9.9.9"  # type: ignore[misc]


def test_the_pin_is_the_approved_version_and_no_tree_is_accepted_yet() -> None:
    """Brain plan section 4 (Grok Build 1.0.52); O2 grok 05/05b (CAPTURED)."""
    assert GROK_SPEC.version_pin == "1.0.52"
    assert GROK_SPEC.tree_sha256 is None
    assert GROK_SPEC.version_argv == ("--version",)
    assert GROK_SPEC.binary_name == "grok"


def test_the_argument_template_is_the_documented_recommendation_from_the_capture() -> None:
    assert GROK_SPEC.argv_template == GROK_ARGV
    assert GROK_ARGV[GROK_ARGV.index("--disallowed-tools") + 1] == GROK_DENYLIST
    assert GROK_ARGV[GROK_ARGV.index("--tools") + 1] == "todo_write"
    assert GROK_ARGV[GROK_ARGV.index("--max-turns") + 1] == "1"
    assert sorted(token for token in GROK_ARGV if token.startswith("{")) == [
        "{cwd}",
        "{model}",
        "{prompt}",
        "{schema_json}",
    ]


def test_no_grok_token_is_a_never_flag() -> None:
    tokens = {*GROK_SPEC.argv_template, *GROK_SPEC.login_argv, *(GROK_SPEC.status_argv or ())}
    assert not tokens & GROK_NEVER
    assert not any("setup-token" in token for token in tokens)


def test_how_the_prompt_and_the_answer_travel() -> None:
    assert (GROK_SPEC.prompt_via, GROK_SPEC.system_via) == (PromptVia.ARGV, SystemVia.PROMPT)
    assert GROK_SPEC.prompt_max_bytes == MAX_ARG_BYTES == 32 * 4096 - 1
    assert GROK_SPEC.io_mode is IoMode.PIPE
    assert GROK_SPEC.output_kind is OutputKind.GROK_JSON_ENVELOPE
    assert GROK_SPEC.schema_mode is SchemaMode.NATIVE


def test_render_argv_replaces_the_four_placeholders() -> None:
    argv = render_argv(
        GROK_SPEC,
        {"cwd": "/e", "prompt": "two words\nand a line", "schema_json": "{}", "model": "grok-4.7"},
    )
    assert argv[argv.index("--cwd") + 1] == "/e"
    assert argv[argv.index("-p") + 1] == "two words\nand a line"
    assert argv[argv.index("--json-schema") + 1] == "{}"
    assert argv[argv.index("-m") + 1] == "grok-4.7"
    assert len(argv) == len(GROK_ARGV)


def test_the_child_environment_is_constants_plus_the_grok_pair() -> None:
    assert GROK_SPEC.env_required == GROK_ENV
    assert GROK_SPEC.autoupdate_env == ("GROK_DISABLE_AUTOUPDATER", "1")
    assert GROK_SPEC.autoupdate_env in GROK_SPEC.env_required
    env = dict(render_env(GROK_SPEC, {"home": "/h", "tmp": "/t"}))
    assert env == {
        **dict(BASE_ENV),
        "HOME": "/h",
        "TMPDIR": "/t",
        "PATH": "/data/bin/grok_cli/1.0.52/bin:/usr/bin:/bin",
        **dict(GROK_ENV),
    }


def test_a_forbidden_environment_name_in_the_grok_spec_is_refused() -> None:
    """B13 mutation (an env-forbidden leak): a grok spec variant carrying a key name is refused
    by ``render_env`` before any process starts."""
    leaky = dataclasses.replace(
        GROK_SPEC, env_required=(*GROK_SPEC.env_required, ("XAI_API_KEY", "x"))
    )
    with pytest.raises(ValueError, match="forbidden environment names"):
        render_env(leaky, {"home": "/h", "tmp": "/t"})


def test_the_version_text_of_the_capture() -> None:
    """O2 grok 05 (CAPTURED): stdout was exactly ``grok 1.0.52 (0920c8169e27)``."""
    assert version_of(GROK_SPEC, "grok 1.0.52 (0920c8169e27)\n") == "1.0.52"
    assert version_reason(GROK_SPEC, "grok 1.0.52 (0920c8169e27)") is None
    assert version_reason(GROK_SPEC, "grok 1.0.53 (0920c8169e27)") is (BrainReason.VERSION_MISMATCH)
    assert version_reason(GROK_SPEC, "garbage") is BrainReason.CLI_ERROR


def test_the_status_texts_are_captured() -> None:
    """O2 grok 01 and s11 (both CAPTURED): the TEXT carries the state; the exit code is 0 both
    ways, so it is never read."""
    ok = parse_status(ProviderId.GROK_CLI, "You are logged in with grok.com.\n")
    assert (ok.signed_in, ok.auth_method, ok.reason) == (True, "grok.com", None)
    out = parse_status(ProviderId.GROK_CLI, "You are not authenticated.\n")
    assert (out.signed_in, out.reason) == (False, BrainReason.NOT_SIGNED_IN)
    for text in ("", "No cached credentials found. Run `grok login` first.\n"):
        other = parse_status(ProviderId.GROK_CLI, text)
        assert (other.signed_in, other.reason) == (None, BrainReason.CLI_ERROR), text


def test_status_sign_in_and_sign_out_commands() -> None:
    assert GROK_SPEC.status_argv == ("models",)
    assert GROK_SPEC.status_parser is StatusParser.GROK_MODELS_STATUS
    # ai-tools runbook: the device-auth flow (plain 'grok login' is browser OAuth, unusable here)
    assert GROK_SPEC.login_argv == ("login", "--device-auth")
    assert GROK_SPEC.login_kind is LoginKind.DEVICE_CODE
    assert GROK_SPEC.logout_argv is None  # never captured
    assert GROK_SPEC.logout_menu_key is None


def test_every_sign_in_url_is_refused_until_the_screen_is_captured() -> None:
    assert GROK_SPEC.login_url_hosts == frozenset()


def test_the_model_grammar_keeps_grok_on_its_family() -> None:
    """O2 finding 1: the account's model list held only grok-4.7."""
    assert model_accepted(GROK_SPEC, "grok-4.7")
    for model in ("gpt-6-luna", "gemini-3-pro", "sonnet", "", "grok-4.7\n", "grok-4.7;x"):
        assert not model_accepted(GROK_SPEC, model), model


def test_the_anchored_texts_and_their_reasons() -> None:
    """O2 grok 04/04b (CAPTURED): the clap argument errors; nothing else is anchored, so an
    uncaptured quota text is CLI_ERROR, never a guess."""
    usage, value = GROK_SPEC.error_texts
    assert re.match(usage.pattern, "unexpected argument '--no-such-flag' found")
    assert re.match(value.pattern, "invalid value 'yaml' for '--output-format <OUTPUT_FORMAT>'")
    for row in GROK_SPEC.error_texts:
        assert (row.reason, row.provenance, row.resets) == (
            BrainReason.CLI_ERROR,
            Provenance.CAPTURED,
            False,
        )
        assert row.source


def test_the_lockdown_is_the_argv_denylist() -> None:
    """O2 finding 7: the json envelope carries no tool field, so the lockdown rests on the
    pinned argv (the unit tests above pin it token for token)."""
    assert GROK_SPEC.lockdown_tools == frozenset()
    assert GROK_SPEC.lockdown_init_required is False


def test_grok_may_be_enabled_and_copilot_still_waits_for_its_adapter() -> None:
    """keys.py: B13 lifts the grok enable check with its adapter; copilot's stays (B13)."""

    def key_of(provider: ProviderId) -> Key[bool]:
        (key,) = [
            key for key in PROVIDER_ENABLED_KEYS if key.name == f"provider.{provider.value}.enabled"
        ]
        return key

    assert key_of(ProviderId.GROK_CLI).check is None
    blocked = key_of(ProviderId.COPILOT_CLI).check
    assert blocked is not None
    for value in (True, False):
        assert (blocked(value) is not None) is value


def test_what_is_still_unverified_is_named_with_the_step_that_settles_it() -> None:
    assert GROK_SPEC.unverified
    assert all(re.search(r"\(B\d+", item) or "O2" in item for item in GROK_SPEC.unverified)
    text = "\n".join(GROK_SPEC.unverified)
    for missing in ("login_url_hosts", "tree_sha256", "quota", "tool"):
        assert missing in text, missing
