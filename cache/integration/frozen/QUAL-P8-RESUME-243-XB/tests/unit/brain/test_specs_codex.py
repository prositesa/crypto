"""The pinned provider spec of ChatGPT (codex_cli; brain plan wave 2.1, task B13, Codex slice).

Every table here is typed in from the brain plan, the ai-tools runbook and the O2 codex captures
(2026-10-15: case1 login status, case4 invalid flag, case5 version; 2026-10-24: case1b signed-out
status, case2's dead-token failure stream), never read back from
``trader_domain.brain_specs``. The success and schema JSONL streams are CAPTURED too (O2
case2-exec-success and case3-exec-schema-unsatisfiable of 2026-10-24, corpus S01 and S02):
``test_cli_parsers_codex.py`` replays them from their fixture files, beside the verbatim replay of
the captured failure stream and SYNTHETIC streams that each pin one rule of the item model.
"""

import dataclasses
import re
from typing import Final

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import (
    AuthStatus,
    UrlRefusal,
    check_login_url,
    extract_login,
    parse_status,
    version_of,
    version_reason,
)
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_specs import (
    BASE_ENV,
    CODEX_SPEC,
    SPECS,
    IoMode,
    LoginKind,
    OutputKind,
    PromptVia,
    Provenance,
    StatusParser,
    SystemVia,
    binary_path,
    model_accepted,
    paste_code_accepted,
    render_argv,
    render_env,
    spec_of,
)
from trader_domain.brain_wire import MAX_USER_TEXT_BYTES, BrainReason

# O2 case4's accepted flags, with AMENDMENT 6/PC2-19 removing -o/{last_file}.
# attestd owns the invocation and reads the final JSONL event through its own pipe.
CODEX_ARGV: Final = (
    "exec", "-", "--json", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
    "-c", "features.shell_tool=false", "-c", "features.unified_exec=false",
    "-c", "web_search=disabled", "-c", "check_for_update_on_startup=false",
    "-m", "{model}", "--output-schema", "{schema_file}",
)  # fmt: skip
# Brain plan C14 and the ai-tools plan's never-list ("Never use --dangerously-skip-permissions,
# --yolo, danger-full-access, ..., --bare"): what a codex call must never see. ``-c`` and
# ``--sandbox`` are REQUIRED for codex (C14), so they are not in this set; their values are
# pinned instead.
CODEX_NEVER: Final = frozenset(
    {
        "--bare", "--restricted", "setup-token", "--console", "--yolo",
        "--dangerously-skip-permissions", "--continue", "--resume", "--conversation",
        "--remote-control", "--mode",
    }
)  # fmt: skip
CODEX_C_OVERRIDES: Final = frozenset(
    {
        "features.shell_tool=false",
        "features.unified_exec=false",
        "web_search=disabled",
        "check_for_update_on_startup=false",
    }
)
CODEX_ENV: Final = (("CODEX_HOME", "{home}/.codex"),)
# O2 case1 (CAPTURED): the signed-in status line of codex-cli 0.162.1, on standard error.
SIGNED_IN_LINE: Final = "Logged in using ChatGPT"
# O2 case1b (CAPTURED 2026-10-24): the signed-out status line, on standard error with exit 1.
SIGNED_OUT_LINE: Final = "Not logged in"


def test_the_spec_is_registered_and_frozen() -> None:
    assert spec_of(ProviderId.CODEX_CLI) is SPECS[ProviderId.CODEX_CLI] is CODEX_SPEC
    with pytest.raises(dataclasses.FrozenInstanceError):
        CODEX_SPEC.version_pin = "9.9.9"  # type: ignore[misc]


def test_the_pin_is_the_approved_version_and_no_tree_is_accepted_yet() -> None:
    """Brain plan section 4 (Codex rust-v0.162.1); O2 case5: ``codex-cli 0.162.1``."""
    assert CODEX_SPEC.version_pin == "0.162.1"
    assert CODEX_SPEC.tree_sha256 is None
    assert CODEX_SPEC.version_argv == ("--version",)
    assert binary_path(CODEX_SPEC) == "/data/bin/codex_cli/0.162.1/bin/codex"


def test_the_argument_template_is_the_captured_flag_set_with_the_no_file_amendment() -> None:
    assert CODEX_SPEC.argv_template == CODEX_ARGV
    assert CODEX_ARGV[CODEX_ARGV.index("--sandbox") + 1] == "read-only"
    assert (CODEX_ARGV[0], CODEX_ARGV[1]) == ("exec", "-")
    overrides = {CODEX_ARGV[index + 1] for index, token in enumerate(CODEX_ARGV) if token == "-c"}
    assert overrides == CODEX_C_OVERRIDES
    assert sorted(token for token in CODEX_ARGV if token.startswith("{")) == [
        "{model}",
        "{schema_file}",
    ]


def test_no_codex_token_is_a_never_flag_and_the_sandbox_is_never_widened() -> None:
    """Brain plan C14, the B6 must-NOT list and the ai-tools never-list, for codex."""
    tokens = {*CODEX_SPEC.argv_template, *CODEX_SPEC.login_argv, *(CODEX_SPEC.status_argv or ())}
    assert not tokens & CODEX_NEVER
    assert "danger-full-access" not in tokens
    for index, token in enumerate(CODEX_SPEC.argv_template):
        if token == "--sandbox":
            assert CODEX_SPEC.argv_template[index + 1] == "read-only"


def test_how_the_prompt_and_the_answer_travel() -> None:
    assert (CODEX_SPEC.prompt_via, CODEX_SPEC.system_via) == (PromptVia.STDIN, SystemVia.PROMPT)
    assert CODEX_SPEC.prompt_max_bytes == MAX_USER_TEXT_BYTES == 96 * 1024
    assert CODEX_SPEC.io_mode is IoMode.PIPE
    assert CODEX_SPEC.output_kind is OutputKind.CODEX_JSONL
    assert CODEX_SPEC.schema_mode is SchemaMode.NATIVE


def test_render_argv_replaces_only_the_model_and_schema_placeholders() -> None:
    argv = render_argv(
        CODEX_SPEC,
        {
            "model": "gpt-6-luna",
            "schema_file": "/r/in/schema.json",
        },
    )
    assert argv[1] == "-"
    assert argv[argv.index("-m") + 1] == "gpt-6-luna"
    assert argv[argv.index("--output-schema") + 1] == "/r/in/schema.json"
    assert len(argv) == len(CODEX_ARGV)
    with pytest.raises(ValueError, match="does not have"):
        render_argv(CODEX_SPEC, {"model": "m", "schema_file": "s", "last_file": "l"})


def test_codex_answers_through_jsonl_instead_of_a_provider_writable_file() -> None:
    assert CODEX_SPEC.output_kind is OutputKind.CODEX_JSONL
    assert CODEX_SPEC.io_mode is IoMode.PIPE
    assert "--json" in CODEX_SPEC.argv_template
    assert "{last_file}" not in CODEX_SPEC.argv_template
    assert not any(
        token.startswith(("-o", "--output-last-message")) for token in CODEX_SPEC.argv_template
    )


def test_the_child_environment_is_constants_plus_codex_home() -> None:
    assert CODEX_SPEC.env_required == CODEX_ENV
    env = dict(render_env(CODEX_SPEC, {"home": "/home/ai/codex_cli/accounts/acc_X", "tmp": "/t"}))
    assert env == {
        **dict(BASE_ENV),
        "PATH": "/data/bin/codex_cli/0.162.1/bin:/usr/bin:/bin",
        "HOME": "/home/ai/codex_cli/accounts/acc_X",
        "TMPDIR": "/t",
        "CODEX_HOME": "/home/ai/codex_cli/accounts/acc_X/.codex",
    }


def test_the_update_check_is_an_argv_token_not_an_environment_name() -> None:
    """O2 case4 (CAPTURED): ``-c check_for_update_on_startup=false``; no env switch is known."""
    assert CODEX_SPEC.autoupdate_env is None
    assert "check_for_update_on_startup=false" in CODEX_SPEC.argv_template


def test_the_version_text_of_the_capture() -> None:
    """O2 case5 (CAPTURED): stdout was exactly ``codex-cli 0.162.1``."""
    assert version_of(CODEX_SPEC, "codex-cli 0.162.1\n") == "0.162.1"
    assert version_reason(CODEX_SPEC, "codex-cli 0.162.1") is None
    assert version_reason(CODEX_SPEC, "codex-cli 0.163.0") is BrainReason.VERSION_MISMATCH
    assert version_reason(CODEX_SPEC, "garbage") is BrainReason.CLI_ERROR


def test_the_status_probe_signed_in_and_signed_out_lines_are_captured() -> None:
    """O2 case1 (CAPTURED): signed-in line on stderr, exit 0. O2 case1b (CAPTURED 2026-10-24):
    "Not logged in" on stderr with a fresh empty CODEX_HOME, exit 1."""
    status = parse_status(ProviderId.CODEX_CLI, f"{SIGNED_IN_LINE}\n")
    assert (status.signed_in, status.auth_method, status.reason) == (True, "chatgpt", None)
    out = parse_status(ProviderId.CODEX_CLI, "Not logged in\n")
    assert (out.signed_in, out.reason) == (False, BrainReason.NOT_SIGNED_IN)
    # O2 2026-10-24: the probe said signed-in the same day a call died on the revoked token —
    # the probe reads the local file, so an unknown text is CLI_ERROR, never a guess
    for text in ("", "Logged in using ChatGPT Plus\n"):
        other = parse_status(ProviderId.CODEX_CLI, text)
        assert (other.signed_in, other.reason) == (None, BrainReason.CLI_ERROR), text


@pytest.mark.parametrize(
    "text",
    [
        f"{SIGNED_IN_LINE}\n{SIGNED_OUT_LINE}\n",
        f"{SIGNED_OUT_LINE}\n{SIGNED_IN_LINE}\n",
    ],
)
def test_two_conflicting_status_lines_are_unknown_in_either_order(text: str) -> None:
    """Section 6 (fail closed): exactly one state line decides, so both lines together are an
    UNKNOWN sign-in with CLI_ERROR, never the state of whichever line the parser meets first.
    Mutant that turns both cases RED: the old first-match-wins branch of
    ``parse_codex_login_status`` (signed in with ``chatgpt`` whenever the signed-in line appears).
    """
    # The valid controls: each captured line alone still reaches its own state.
    alone_in = parse_status(ProviderId.CODEX_CLI, f"{SIGNED_IN_LINE}\n")
    alone_out = parse_status(ProviderId.CODEX_CLI, f"{SIGNED_OUT_LINE}\n")
    assert (alone_in.signed_in, alone_in.auth_method, alone_in.reason) == (True, "chatgpt", None)
    assert (alone_out.signed_in, alone_out.reason) == (False, BrainReason.NOT_SIGNED_IN)
    assert parse_status(ProviderId.CODEX_CLI, text) == AuthStatus(
        signed_in=None,
        auth_method=None,
        api_provider=None,
        plan=None,
        reason=BrainReason.CLI_ERROR,
    )


def test_status_sign_in_and_sign_out_commands() -> None:
    assert CODEX_SPEC.status_argv == ("login", "status")
    assert CODEX_SPEC.status_parser is StatusParser.CODEX_LOGIN_STATUS
    # ai-tools runbook, sign-in step 3: the device-code flow
    assert CODEX_SPEC.login_argv == ("login", "--device-auth")
    assert CODEX_SPEC.login_kind is LoginKind.DEVICE_CODE
    # never captured: the sign-out command stays unknown
    assert CODEX_SPEC.logout_argv is None
    assert CODEX_SPEC.logout_menu_key is None
    assert CODEX_SPEC.success_detector is None


def test_every_sign_in_url_is_refused_until_the_screen_is_captured() -> None:
    """B13: the device-auth host (the plan expects auth.openai.com) is UNVERIFIED, so the empty
    host set refuses every URL, phishing-shaped or not (fail closed)."""
    assert CODEX_SPEC.login_url_hosts == frozenset()
    assert check_login_url("https://auth.openai.com/device", CODEX_SPEC.login_url_hosts) is (
        UrlRefusal.HOST
    )
    view = extract_login("Open https://auth.openai.com/device and enter ABCD-1234", CODEX_SPEC)
    assert view.refusal is UrlRefusal.HOST
    assert view.url is None
    # the code shape was never captured: no device code is extracted from any screen
    assert view.device_code is None
    assert not paste_code_accepted(CODEX_SPEC, "ABCD-1234")


def test_a_forbidden_environment_name_in_the_codex_spec_is_refused() -> None:
    """B13 mutation (an env-forbidden leak): a codex spec variant carrying a key name is refused
    by ``render_env`` before any process starts."""
    leaky = dataclasses.replace(CODEX_SPEC, env_required=(("OPENAI_API_KEY", "x"),))
    with pytest.raises(ValueError, match="forbidden environment names"):
        render_env(leaky, {"home": "/h", "tmp": "/t"})


def test_the_model_grammar_keeps_chatgpt_on_the_gpt_family() -> None:
    """docs/research/ai-providers.md: the runbook model is gpt-6-luna (bundled catalog)."""
    assert model_accepted(CODEX_SPEC, "gpt-6-luna")
    assert model_accepted(CODEX_SPEC, "gpt-5")
    for model in ("sonnet", "gemini-3-pro", "", "gpt-6-luna\n", "gpt-6-luna;x"):
        assert not model_accepted(CODEX_SPEC, model), model


def test_the_anchored_texts_and_their_reasons() -> None:
    """Two anchored rows, both CAPTURED: the clap usage error (case4; matched after the
    ``error:`` prefix is stripped) and the dead-token 401 text (case2 of 2026-10-24). No quota
    text is captured, so an uncaptured quota text is CLI_ERROR, never a guess."""
    rows = CODEX_SPEC.error_texts
    assert len(rows) == 2
    usage, dead_token = rows
    assert re.match(usage.pattern, "unexpected argument '--no-such-flag' found")
    assert (usage.reason, usage.provenance, usage.resets) == (
        BrainReason.CLI_ERROR,
        Provenance.CAPTURED,
        False,
    )
    assert re.match(dead_token.pattern, "workspace routing discovery unauthorized (401)")
    assert (dead_token.reason, dead_token.provenance, dead_token.resets) == (
        BrainReason.NOT_SIGNED_IN,
        Provenance.CAPTURED,
        False,
    )
    for row in rows:
        assert row.source


def test_the_lockdown_is_the_item_type_watch() -> None:
    """B13: no tool or MCP server may appear; codex has no init event, so the JSONL item-type
    watch (brain_cli.parse_codex_stream) is the guard."""
    assert CODEX_SPEC.lockdown_tools == frozenset()
    assert CODEX_SPEC.lockdown_init_required is False


def test_what_is_still_unverified_is_named_with_the_step_that_settles_it() -> None:
    assert CODEX_SPEC.unverified
    assert all(re.search(r"\(B\d+", item) or "O2" in item for item in CODEX_SPEC.unverified)
    text = "\n".join(CODEX_SPEC.unverified)
    for missing in ("login_url_hosts", "code_regex", "tree_sha256", "quota", "sandbox"):
        assert missing in text, missing
