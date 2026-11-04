"""The ``key`` and ``secret`` commands: behaviour, exit codes and what they print."""

import getpass
import io
import os
import subprocess
import sys
from pathlib import Path
from typing import TextIO

import pytest

from tests.unit.vault.support import (
    STEP_1B_NS,
    FakeConsole,
    RunResult,
    canary,
    run,
)
from trader.admin.vault import commands, console
from trader.admin.vault.commands import (
    EXIT_FAILURE,
    EXIT_OK,
    EXIT_USAGE,
    MIN_SECRET_BYTES,
    Command,
    command_registry,
    usage_lines,
)
from trader.admin.vault.console import StdConsole
from trader.admin.vault.errors import ConsoleUnavailableError
from trader.admin.vault.fileformat import FileKeys
from trader.admin.vault.keypairs import KeyManager, private_entry, record_entry
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.production import ProductionVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.vaultkey import IntakeProblem
from trader_domain.clock import ManualClock

API_KEY_ID = "Ab1" * 21 + "x"
PEM_RE_LINES = ("-----BEGIN PUBLIC KEY-----", "-----END PUBLIC KEY-----")


def pem_block(text: str) -> str:
    lines = text.splitlines()
    start = lines.index(PEM_RE_LINES[0])
    end = lines.index(PEM_RE_LINES[1])
    return "\n".join(lines[start : end + 1]) + "\n"


def generated(vault: InMemoryVault, label: str = "binance_read") -> RunResult:
    result = run(["key", "generate", label], vault=vault)
    assert result.code == EXIT_OK
    return result


# -- the registry ------------------------------------------------------------------------------


def test_the_registry_lists_exactly_the_documented_commands() -> None:
    assert set(command_registry()) == {
        ("key", "generate"),
        ("key", "public"),
        ("key", "list"),
        ("key", "set-id"),
        ("key", "verify"),
        ("key", "delete"),
        ("secret", "set"),
        ("secret", "list"),
        ("secret", "delete"),
        ("vault", "new-key"),
        ("vault", "init"),
        ("vault", "status"),
        ("vault", "check"),
        ("vault", "rotate"),
        ("vault", "backup"),
        ("vault", "restore"),
    }


def test_every_command_has_a_summary_and_a_callable_handler() -> None:
    for (group, name), command in command_registry().items():
        assert isinstance(command, Command)
        assert (command.group, command.name) == (group, name)
        assert command.summary
        assert callable(command.handler)


def test_the_registry_cannot_be_changed_by_a_caller() -> None:
    registry = command_registry()
    with pytest.raises(TypeError):
        registry[("key", "export")] = next(iter(registry.values()))  # type: ignore[index]
    assert ("key", "export") not in command_registry()


def test_no_command_can_print_or_export_a_private_key() -> None:
    names = {name for group, name in command_registry() if group in {"key", "secret"}}
    assert not {"export", "private", "show-private", "backup", "dump", "reveal", "get"} & names


def test_the_usage_text_names_every_command_and_the_rule_about_arguments() -> None:
    text = "\n".join(usage_lines())
    for group, name in command_registry():
        assert f"{group} {name}" in text
    assert "never accepted as arguments" in text


def test_unknown_or_missing_commands_print_usage_and_exit_2() -> None:
    for argv in ([], ["key"], ["key", "nope"], ["nope", "generate"], ["secret"]):
        result = run(argv)
        assert result.code == EXIT_USAGE
        assert "commands:" in result.stderr
        assert result.stdout == ""


def test_an_unknown_command_is_not_echoed() -> None:
    typed = canary()
    result = run(["key", typed])
    assert result.code == EXIT_USAGE
    assert typed not in result.everything


# -- key generate ------------------------------------------------------------------------------


def test_generate_prints_the_public_key_and_the_fingerprint_and_stores_the_pair() -> None:
    vault = InMemoryVault()
    result = generated(vault)
    record = KeyManager(vault, ManualClock(0)).record("binance_read")
    assert pem_block(result.stdout) == KeyManager(vault, ManualClock(0)).public_key_pem(
        "binance_read"
    )
    assert record.fingerprint_sha256 in result.stdout
    assert "binance_read" in result.stdout
    assert "ed25519" in result.stdout
    assert result.stderr == ""
    assert vault.names() == ("key_binance_read_meta", "key_binance_read_private")
    assert f"{vault.namespace}/key_binance_read_private" in result.stdout


def test_generate_prints_the_creation_time_from_the_clock() -> None:
    clock = ManualClock(STEP_1B_NS)
    result = run(["key", "generate", "binance_read"], clock=clock)
    assert "created UTC:  2026-10-09T00:00:00Z" in result.stdout
    clock.advance_ns(3_661_000_000_000)  # 1 h 1 min 1 s later
    later = run(["key", "generate", "binance_trade"], clock=clock)
    assert "created UTC:  2026-10-09T01:01:01Z" in later.stdout


def test_generate_says_where_the_private_key_is_and_that_it_is_never_shown() -> None:
    result = generated(InMemoryVault())
    assert "never printed, exported or written to a file" in result.stdout
    assert "PRIVATE KEY" not in result.stdout


def test_generate_prints_the_format_caveat_and_the_next_step() -> None:
    result = generated(InMemoryVault())
    assert "-4057" in result.stdout
    assert "key set-id binance_read" in result.stdout


def test_generate_says_how_to_copy_the_key_and_not_to_save_it_with_a_redirect() -> None:
    """SAFE-09: the user pastes the key into the exchange's page; a saved file may be refused."""
    result = generated(InMemoryVault())
    note = " ".join(result.stdout.split())
    assert "pipe it with '| clip'" in note
    assert "Do not save it with '>' in Windows PowerShell" in note
    assert "byte-order mark" in note
    assert note.index("Do not save it") > note.index("END PUBLIC KEY")
    assert result.stderr == ""


def test_generate_twice_with_one_label_refuses_and_prints_no_key() -> None:
    vault = InMemoryVault()
    generated(vault)
    before = vault.names()
    again = run(["key", "generate", "binance_read"], vault=vault)
    assert again.code == EXIT_FAILURE
    assert "already exists" in again.stderr
    assert "BEGIN" not in again.everything
    assert vault.names() == before


def test_generate_refuses_a_bad_label_without_echoing_it() -> None:
    typed = canary("Not A Label ")
    result = run(["key", "generate", typed])
    assert result.code == EXIT_USAGE
    assert typed not in result.everything
    assert "invalid key label" in result.stderr


def test_generate_needs_exactly_one_argument() -> None:
    assert run(["key", "generate"]).code == EXIT_USAGE
    surplus = canary()
    result = run(["key", "generate", "a_label", surplus])
    assert result.code == EXIT_USAGE
    assert surplus not in result.everything


# -- key public --------------------------------------------------------------------------------


def test_public_prints_only_the_pem_on_stdout_so_that_a_pipe_carries_nothing_else() -> None:
    vault = InMemoryVault()
    first = generated(vault)
    result = run(["key", "public", "binance_read"], vault=vault)
    assert result.code == EXIT_OK
    assert result.stdout == pem_block(first.stdout)


def test_public_says_on_stderr_how_to_copy_the_key_and_not_to_save_it_with_a_redirect() -> None:
    """SAFE-09: ``key public x > public.pem`` in Windows PowerShell writes a BOM or UTF-16."""
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "public", "binance_read"], vault=vault)
    note = " ".join(result.stderr.split())
    assert "pipe it with '| clip'" in note
    assert "Do not save it with '>' in Windows PowerShell" in note
    assert "byte-order mark" in note
    assert "UTF-16" in note
    assert "-----BEGIN" in note
    assert "BEGIN PUBLIC KEY" not in result.stderr  # the key itself stays on stdout


def test_the_note_is_not_part_of_what_a_pipe_or_a_redirect_receives() -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "public", "binance_read"], vault=vault)
    assert "clip" not in result.stdout
    assert "PowerShell" not in result.stdout
    assert result.stdout.splitlines()[0] == "-----BEGIN PUBLIC KEY-----"
    assert result.stdout.splitlines()[-1] == "-----END PUBLIC KEY-----"


def test_public_for_an_unknown_label_fails() -> None:
    result = run(["key", "public", "nothing_here"])
    assert result.code == EXIT_FAILURE
    assert "no key pair labelled nothing_here" in result.stderr
    assert result.stdout == ""


# -- key list ----------------------------------------------------------------------------------


def test_list_with_no_keys() -> None:
    result = run(["key", "list"])
    assert result.code == EXIT_OK
    assert "No key pairs are stored." in result.stdout


def test_list_shows_labels_status_and_fingerprints_and_no_secret() -> None:
    vault = InMemoryVault()
    generated(vault, "binance_read")
    generated(vault, "binance_trade")
    run(["key", "set-id", "binance_read"], vault=vault, hidden=[API_KEY_ID, API_KEY_ID])
    result = run(["key", "list"], vault=vault)
    assert result.code == EXIT_OK
    manager = KeyManager(vault, ManualClock(0))
    for label in ("binance_read", "binance_trade"):
        assert label in result.stdout
        assert manager.record(label).fingerprint_sha256 in result.stdout
    assert "OK" in result.stdout
    assert "set" in result.stdout
    assert "not set" in result.stdout
    assert API_KEY_ID not in result.everything
    with vault.fetch(private_entry("binance_read")) as private:
        assert private.reveal().hex() not in result.everything


def test_list_warns_about_a_damaged_pair() -> None:
    vault = InMemoryVault()
    generated(vault)
    vault.delete(private_entry("binance_read"))
    result = run(["key", "list"], vault=vault)
    assert "MISSING_PRIVATE" in result.stdout
    assert "do not use it" in result.stdout


# -- key set-id --------------------------------------------------------------------------------


def test_set_id_reads_twice_from_the_hidden_prompt_and_stores_it() -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "set-id", "binance_read"], vault=vault, hidden=[API_KEY_ID, API_KEY_ID])
    assert result.code == EXIT_OK
    assert [kind for kind, _ in result.console.prompts] == ["hidden", "hidden"]
    assert KeyManager(vault, ManualClock(0)).api_key_id("binance_read") == API_KEY_ID
    assert API_KEY_ID not in result.everything
    assert "64 characters" in result.stdout


def test_set_id_strips_the_whitespace_of_a_paste() -> None:
    vault = InMemoryVault()
    generated(vault)
    padded = f"  {API_KEY_ID}\t"
    result = run(["key", "set-id", "binance_read"], vault=vault, hidden=[padded, padded])
    assert result.code == EXIT_OK
    assert KeyManager(vault, ManualClock(0)).api_key_id("binance_read") == API_KEY_ID


def test_set_id_with_two_different_entries_stores_nothing() -> None:
    vault = InMemoryVault()
    generated(vault)
    other = "Zz9" * 21 + "q"
    result = run(["key", "set-id", "binance_read"], vault=vault, hidden=[API_KEY_ID, other])
    assert result.code == EXIT_FAILURE
    assert "differ" in result.stderr
    assert KeyManager(vault, ManualClock(0)).api_key_id("binance_read") is None
    assert API_KEY_ID not in result.everything
    assert other not in result.everything


def test_set_id_with_a_malformed_id_stores_nothing_and_does_not_echo_it() -> None:
    vault = InMemoryVault()
    generated(vault)
    bad = canary() + " with spaces"
    result = run(["key", "set-id", "binance_read"], vault=vault, hidden=[bad, bad])
    assert result.code == EXIT_FAILURE
    assert "invalid API key id" in result.stderr
    assert bad not in result.everything
    assert KeyManager(vault, ManualClock(0)).api_key_id("binance_read") is None


def test_set_id_for_an_unknown_label_fails_before_asking_for_anything() -> None:
    result = run(["key", "set-id", "nothing_here"], hidden=[API_KEY_ID, API_KEY_ID])
    assert result.code == EXIT_FAILURE
    assert result.console.prompts == []


def test_set_id_when_input_ends_changes_nothing() -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "set-id", "binance_read"], vault=vault, hidden=[])
    assert result.code == EXIT_FAILURE
    assert "nothing was changed" in result.stderr
    assert KeyManager(vault, ManualClock(0)).api_key_id("binance_read") is None


# -- key verify --------------------------------------------------------------------------------


def test_verify_reports_a_matching_pair() -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "verify", "binance_read"], vault=vault)
    assert result.code == EXIT_OK
    assert "belongs to the stored public key" in result.stdout


def test_verify_reports_a_mismatch_with_exit_1() -> None:
    vault = InMemoryVault()
    generated(vault, "first_key")
    generated(vault, "second_key")
    with vault.fetch(private_entry("second_key")) as other:
        vault.store(private_entry("first_key"), other)
    result = run(["key", "verify", "first_key"], vault=vault)
    assert result.code == EXIT_FAILURE
    assert "does not belong" in result.stderr


# -- key delete --------------------------------------------------------------------------------


def test_delete_needs_the_label_typed_back() -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "delete", "binance_read"], vault=vault, visible=["binance_read"])
    assert result.code == EXIT_OK
    assert vault.names() == ()
    assert [kind for kind, _ in result.console.prompts] == ["visible"]
    assert "Revoke the matching API key" in result.stdout


@pytest.mark.parametrize("answer", ["", "yes", "y", "binance_trade", "BINANCE_READ"])
def test_delete_with_any_other_answer_deletes_nothing(answer: str) -> None:
    vault = InMemoryVault()
    generated(vault)
    before = vault.names()
    result = run(["key", "delete", "binance_read"], vault=vault, visible=[answer])
    assert result.code == EXIT_FAILURE
    assert "nothing was deleted" in result.stderr
    assert vault.names() == before


def test_delete_of_an_unknown_label_does_not_prompt() -> None:
    result = run(["key", "delete", "nothing_here"], visible=["nothing_here"])
    assert result.code == EXIT_FAILURE
    assert result.console.prompts == []


def test_delete_when_input_ends_deletes_nothing() -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "delete", "binance_read"], vault=vault)
    assert result.code == EXIT_FAILURE
    assert len(vault.names()) == 2


def test_delete_also_cleans_a_half_pair() -> None:
    vault = InMemoryVault()
    generated(vault)
    vault.delete(record_entry("binance_read"))
    result = run(["key", "delete", "binance_read"], vault=vault, visible=["binance_read"])
    assert result.code == EXIT_OK
    assert vault.names() == ()


# -- secret set --------------------------------------------------------------------------------


def test_secret_set_reads_twice_hidden_and_stores_the_value() -> None:
    vault = InMemoryVault()
    value = canary()
    result = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[value, value])
    assert result.code == EXIT_OK
    assert [kind for kind, _ in result.console.prompts] == ["hidden", "hidden"]
    with vault.fetch("fred_api_key") as stored:
        assert stored.reveal() == value.encode()
    assert f"Stored secret fred_api_key ({len(value)} bytes)" in result.stdout
    assert f"{vault.namespace}/fred_api_key" in result.stdout
    assert value not in result.everything


def test_every_value_read_from_a_hidden_prompt_is_handed_to_the_masker() -> None:
    value, other = canary(), canary("Other")
    result = run(["secret", "set", "fred_api_key"], hidden=[value, other])  # the two differ
    assert result.context.masker.mask(f"a{value}b{other}c") == "a***b***c"
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "set-id", "binance_read"], vault=vault, hidden=[API_KEY_ID, API_KEY_ID])
    assert result.context.masker.mask(f"id={API_KEY_ID}") == "id=***"


def test_the_private_key_of_a_new_pair_is_handed_to_the_masker() -> None:
    vault = InMemoryVault()
    result = generated(vault)
    with vault.fetch(private_entry("binance_read")) as private:
        der = private.reveal()
    assert result.context.masker.mask(f"x{der.hex()}y") == "x***y"


def test_secret_set_replaces_and_says_so() -> None:
    vault = InMemoryVault()
    first, second = canary("First"), canary("Second")
    run(["secret", "set", "fred_api_key"], vault=vault, hidden=[first, first])
    result = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[second, second])
    assert "Replaced secret fred_api_key" in result.stdout
    with vault.fetch("fred_api_key") as stored:
        assert stored.reveal() == second.encode()
    assert vault.names() == ("fred_api_key",)


def test_secret_set_stores_utf8_text_unchanged() -> None:
    vault = InMemoryVault()
    value = "pässwörd-€-12345"
    run(["secret", "set", "fred_api_key"], vault=vault, hidden=[value, value])
    with vault.fetch("fred_api_key") as stored:
        assert stored.reveal() == value.encode("utf-8")


def test_secret_set_with_two_different_entries_stores_nothing() -> None:
    vault = InMemoryVault()
    first, second = canary("First"), canary("Second")
    result = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[first, second])
    assert result.code == EXIT_FAILURE
    assert vault.names() == ()
    assert first not in result.everything
    assert second not in result.everything


@pytest.mark.parametrize(
    "value", [" leading-space-value", "trailing-space-value ", "tab-at-end-value\t"]
)
def test_secret_set_refuses_surrounding_white_space_instead_of_changing_the_value(
    value: str,
) -> None:
    vault = InMemoryVault()
    result = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[value, value])
    assert result.code == EXIT_FAILURE
    assert "white space" in result.stderr
    assert vault.names() == ()


def test_secret_set_has_a_minimum_length() -> None:
    vault = InMemoryVault()
    too_short = "x" * (MIN_SECRET_BYTES - 1)
    refused = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[too_short, too_short])
    assert refused.code == EXIT_FAILURE
    assert vault.names() == ()
    shortest = "x" * MIN_SECRET_BYTES
    accepted = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[shortest, shortest])
    assert accepted.code == EXIT_OK


def test_secret_set_counts_bytes_not_characters() -> None:
    vault = InMemoryVault()
    four_characters_eight_bytes = "€€"  # two characters, six bytes: still too short
    result = run(
        ["secret", "set", "fred_api_key"], vault=vault, hidden=[four_characters_eight_bytes] * 2
    )
    assert result.code == EXIT_FAILURE


def test_secret_set_refuses_the_namespace_of_key_pairs() -> None:
    vault = InMemoryVault()
    value = canary()
    result = run(["secret", "set", "key_binance_read_private"], vault=vault, hidden=[value, value])
    assert result.code == EXIT_USAGE
    assert "belong to key pairs" in result.stderr
    assert result.console.prompts == []
    assert vault.names() == ()


def test_secret_set_refuses_a_bad_name_before_asking_for_the_secret() -> None:
    value = canary()
    result = run(["secret", "set", "Bad Name"], hidden=[value, value])
    assert result.code == EXIT_USAGE
    assert result.console.prompts == []


def test_secret_set_never_accepts_the_secret_as_an_argument() -> None:
    value = canary()
    vault = InMemoryVault()
    result = run(["secret", "set", "fred_api_key", value], vault=vault, hidden=[value, value])
    assert result.code == EXIT_USAGE
    assert value not in result.everything
    assert vault.names() == ()
    assert result.console.prompts == []


def test_secret_set_when_input_ends_stores_nothing() -> None:
    vault = InMemoryVault()
    result = run(["secret", "set", "fred_api_key"], vault=vault, hidden=[canary()])
    assert result.code == EXIT_FAILURE
    assert vault.names() == ()


def test_secret_set_prompts_do_not_contain_the_value_or_the_name_of_a_key_pair() -> None:
    value = canary()
    result = run(["secret", "set", "fred_api_key"], hidden=[value, value])
    assert all(value not in prompt for _, prompt in result.console.prompts)


# -- secret list / delete ----------------------------------------------------------------------


def test_secret_list_shows_names_and_targets_but_not_values_or_key_pairs() -> None:
    vault = InMemoryVault()
    value = canary()
    run(["secret", "set", "fred_api_key"], vault=vault, hidden=[value, value])
    generated(vault)
    result = run(["secret", "list"], vault=vault)
    assert result.code == EXIT_OK
    assert f"fred_api_key  ->  {vault.namespace}/fred_api_key" in result.stdout
    assert "key_binance_read" not in result.stdout
    assert value not in result.everything


def test_secret_list_when_empty() -> None:
    assert "No secrets are stored." in run(["secret", "list"]).stdout


def test_secret_delete_needs_the_name_typed_back() -> None:
    vault = InMemoryVault()
    value = canary()
    run(["secret", "set", "fred_api_key"], vault=vault, hidden=[value, value])
    refused = run(["secret", "delete", "fred_api_key"], vault=vault, visible=["no"])
    assert refused.code == EXIT_FAILURE
    assert vault.names() == ("fred_api_key",)
    done = run(["secret", "delete", "fred_api_key"], vault=vault, visible=["fred_api_key"])
    assert done.code == EXIT_OK
    assert vault.names() == ()


def test_secret_delete_of_an_unknown_name_fails_without_prompting() -> None:
    result = run(["secret", "delete", "nothing_here"], visible=["nothing_here"])
    assert result.code == EXIT_FAILURE
    assert result.console.prompts == []


def test_secret_delete_cannot_remove_a_key_pair_entry() -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(
        ["secret", "delete", "key_binance_read_private"],
        vault=vault,
        visible=["key_binance_read_private"],
    )
    assert result.code == EXIT_USAGE
    assert len(vault.names()) == 2


# -- the confirmation of a delete needs a person at a console (SAFE-01) ------------------------


def test_a_key_delete_without_an_interactive_console_reads_no_answer_and_deletes_nothing() -> None:
    """``echo binance_read | ... key delete binance_read`` used to destroy the only private key."""
    vault = InMemoryVault()
    generated(vault)
    before = vault.names()
    result = run(
        ["key", "delete", "binance_read"],
        vault=vault,
        visible=["binance_read"],
        interactive=False,
    )
    assert result.code == EXIT_FAILURE
    assert vault.names() == before
    assert result.console.prompts == []
    assert result.console.visible == ["binance_read"], "the typed answer was consumed"
    assert result.console.interactive_checks == [commands.CONFIRM_ACTION]
    assert "interactive console" in result.stderr
    assert "cannot be undone" in result.stderr
    assert result.stdout == ""


def test_a_secret_delete_without_an_interactive_console_deletes_nothing() -> None:
    vault = InMemoryVault()
    value = canary()
    run(["secret", "set", "fred_api_key"], vault=vault, hidden=[value, value])
    result = run(
        ["secret", "delete", "fred_api_key"],
        vault=vault,
        visible=["fred_api_key"],
        interactive=False,
    )
    assert result.code == EXIT_FAILURE
    assert vault.names() == ("fred_api_key",)
    assert result.console.prompts == []
    assert "interactive console" in result.stderr


def test_a_delete_asks_the_console_before_it_prompts_and_then_works_as_before() -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(["key", "delete", "binance_read"], vault=vault, visible=["binance_read"])
    assert result.code == EXIT_OK
    assert vault.names() == ()
    assert result.console.interactive_checks == [commands.CONFIRM_ACTION]
    assert [kind for kind, _ in result.console.prompts] == ["visible"]


def test_a_delete_of_something_that_is_not_there_is_reported_before_the_console_is_asked() -> None:
    result = run(["key", "delete", "nothing_here"], interactive=False)
    assert result.code == EXIT_FAILURE
    assert "no key pair labelled nothing_here" in result.stderr
    assert result.console.interactive_checks == []


@pytest.mark.parametrize(
    "argv",
    [
        ["key", "list"],
        ["key", "verify", "binance_read"],
        ["key", "public", "binance_read"],
        ["secret", "list"],
    ],
)
def test_commands_that_change_nothing_need_no_console(argv: list[str]) -> None:
    vault = InMemoryVault()
    generated(vault)
    result = run(argv, vault=vault, interactive=False)
    assert result.code == EXIT_OK
    assert result.console.interactive_checks == []


# -- the console -------------------------------------------------------------------------------


class NotATerminal(io.StringIO):
    def isatty(self) -> bool:
        return False


class ATerminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_the_real_console_refuses_a_hidden_prompt_when_stdin_is_not_a_terminal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def spy(prompt: str) -> str:
        calls.append(prompt)
        return "x"

    monkeypatch.setattr(sys, "stdin", NotATerminal(canary() + "\n"))
    monkeypatch.setattr(getpass, "getpass", spy)
    with pytest.raises(ConsoleUnavailableError, match="interactive console"):
        StdConsole().read_hidden("Secret: ")
    assert calls == []


def test_the_real_console_refuses_when_there_is_no_stdin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", None)
    with pytest.raises(ConsoleUnavailableError):
        StdConsole().read_hidden("Secret: ")


def test_the_real_console_uses_getpass_on_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    prompts: list[str] = []

    def typed(prompt: str) -> str:
        prompts.append(prompt)
        return "typed"

    monkeypatch.setattr(sys, "stdin", ATerminal())
    monkeypatch.setattr(getpass, "getpass", typed)
    assert StdConsole().read_hidden("Secret: ") == "typed"
    assert prompts == ["Secret: "]


def test_the_real_console_refuses_an_echoing_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    import warnings  # noqa: PLC0415

    def fall_back(prompt: str) -> str:
        del prompt
        warnings.warn("Can not control echo on the terminal.", getpass.GetPassWarning, stacklevel=1)
        return "typed-with-echo"

    monkeypatch.setattr(sys, "stdin", ATerminal())
    monkeypatch.setattr(getpass, "getpass", fall_back)
    with pytest.raises(ConsoleUnavailableError, match="cannot hide"):
        StdConsole().read_hidden("Secret: ")


def test_a_refused_hidden_prompt_ends_the_command_without_storing_anything() -> None:
    class RefusingConsole(FakeConsole):
        def read_hidden(self, prompt: str) -> str:
            del prompt
            raise ConsoleUnavailableError("a secret is read only at an interactive console")

    vault = InMemoryVault()
    out, err = io.StringIO(), io.StringIO()
    context = commands.CommandContext.create(vault, ManualClock(0), RefusingConsole(), out, err)
    code = commands.run_command(context, ["secret", "set", "fred_api_key"])
    assert code == EXIT_FAILURE
    assert "interactive console" in err.getvalue()
    assert vault.names() == ()


TERMINAL_FD = 7001
NOT_TERMINAL_FD = 7002


class FdStream(io.StringIO):
    """A stream with a made-up descriptor that says whether it is a terminal."""

    def __init__(self, *, tty: bool) -> None:
        super().__init__()
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty

    def fileno(self) -> int:
        return TERMINAL_FD if self._tty else NOT_TERMINAL_FD


def set_streams(
    monkeypatch: pytest.MonkeyPatch, stdin: TextIO | None, stdout: TextIO | None
) -> None:
    """Install streams; the made-up terminal descriptor is a console, real ones ask the real OS."""
    real = console._fd_is_console
    monkeypatch.setattr(console, "_fd_is_console", lambda fd: fd == TERMINAL_FD or real(fd))
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(sys, "stdout", stdout)


def test_require_interactive_passes_only_when_stdin_and_stdout_are_both_terminals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_streams(monkeypatch, FdStream(tty=True), FdStream(tty=True))
    StdConsole().require_interactive("an action")  # does not raise


@pytest.mark.parametrize(
    ("stdin_tty", "stdout_tty"), [(False, False), (False, True), (True, False)]
)
def test_require_interactive_refuses_when_either_stream_is_not_a_terminal(
    monkeypatch: pytest.MonkeyPatch, *, stdin_tty: bool, stdout_tty: bool
) -> None:
    set_streams(monkeypatch, FdStream(tty=stdin_tty), FdStream(tty=stdout_tty))
    with pytest.raises(ConsoleUnavailableError) as raised:
        StdConsole().require_interactive("the sentence of the action")
    text = str(raised.value)
    assert text.startswith("the sentence of the action, so it runs only at an interactive console")
    assert "not from a pipe, a script or a redirected output" in text
    assert "run it yourself" in text


def test_require_interactive_refuses_a_missing_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    set_streams(monkeypatch, None, FdStream(tty=True))
    with pytest.raises(ConsoleUnavailableError):
        StdConsole().require_interactive("x")
    set_streams(monkeypatch, FdStream(tty=True), None)
    with pytest.raises(ConsoleUnavailableError):
        StdConsole().require_interactive("x")


def test_require_interactive_refuses_a_terminal_claim_without_a_descriptor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Python wrapper (no file descriptor) cannot be shown to be a console: fail closed."""
    set_streams(monkeypatch, ATerminal(), FdStream(tty=True))
    with pytest.raises(ConsoleUnavailableError):
        StdConsole().require_interactive("x")


def test_require_interactive_refuses_a_closed_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    closed = Path(os.devnull).open(encoding="utf-8")  # noqa: SIM115 - closed on the next line
    closed.close()  # a real closed file: isatty() raises ValueError
    set_streams(monkeypatch, closed, FdStream(tty=True))
    with pytest.raises(ConsoleUnavailableError):
        StdConsole().require_interactive("x")


def test_require_interactive_refuses_the_null_device_although_isatty_says_yes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The native null device must not pass as a person, whatever a wrapper claims."""
    with Path(os.devnull).open(encoding="utf-8") as null:
        set_streams(monkeypatch, null, FdStream(tty=True))
        with pytest.raises(ConsoleUnavailableError):
            StdConsole().require_interactive("x")


def test_the_operating_system_says_a_pipe_a_file_and_the_null_device_are_not_consoles(
    tmp_path: Path,
) -> None:
    read_end, write_end = os.pipe()
    plain = tmp_path / "plain.txt"
    plain.write_text("x", encoding="utf-8")
    null_fd = os.open(os.devnull, os.O_RDONLY)
    file_fd = os.open(plain, os.O_RDONLY)
    descriptors = (read_end, write_end, null_fd, file_fd)
    try:
        assert [console._fd_is_console(fd) for fd in descriptors] == [False] * 4
    finally:
        for fd in descriptors:
            os.close(fd)


# -- the module entry point --------------------------------------------------------------------


def test_python_dash_m_without_arguments_prints_usage_and_exits_2() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "trader.admin.vault"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
        stdin=subprocess.DEVNULL,
    )
    assert done.returncode == EXIT_USAGE
    assert "commands:" in done.stderr
    assert done.stdout == ""


def test_python_dash_m_refuses_a_secret_from_a_pipe_and_stores_nothing() -> None:
    value = canary()
    done = subprocess.run(
        [sys.executable, "-m", "trader.admin.vault", "secret", "set", "pipe_refusal_probe"],
        # two different lines: even if the refusal were broken, the entries would not match and
        # a mismatched answer cannot store a value in the real Linux vault
        input=f"{value}\n{value}-different\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == EXIT_FAILURE
    assert "interactive console" in done.stderr
    assert value not in done.stdout + done.stderr


def test_main_runs_a_command_with_the_pieces_it_composes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from trader.admin.vault import __main__ as entry  # noqa: PLC0415

    vault = InMemoryVault()
    monkeypatch.setattr(entry, "guard_process", lambda: None)
    monkeypatch.setattr(
        entry,
        "production_vault",
        lambda clock, **_kwargs: ProductionVault(
            vault,
            Masker(),
            FileKeys(None, None, (IntakeProblem.KEY_MISSING,)),
            "/data/vault",
            0,
            "trader",
            clock,
        ),
    )
    monkeypatch.setattr(entry, "production_console", FakeConsole)
    assert entry.main(["key", "generate", "binance_read"]) == EXIT_OK
    shown = capsys.readouterr()
    assert "BEGIN PUBLIC KEY" in shown.out
    assert vault.names() == ("key_binance_read_meta", "key_binance_read_private")
    assert entry.main(["key", "list"]) == EXIT_OK


def test_main_without_a_terminal_stores_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from trader.admin.vault import __main__ as entry  # noqa: PLC0415

    vault = InMemoryVault()
    monkeypatch.setattr(entry, "guard_process", lambda: None)
    monkeypatch.setattr(
        entry,
        "production_vault",
        lambda clock, **_kwargs: ProductionVault(
            vault,
            Masker(),
            FileKeys(None, None, (IntakeProblem.KEY_MISSING,)),
            "/data/vault",
            0,
            "trader",
            clock,
        ),
    )
    monkeypatch.setattr(sys, "stdin", NotATerminal(f"{canary()}\n"))
    assert entry.main(["secret", "set", "fred_api_key"]) == EXIT_FAILURE
    assert vault.names() == ()
    shown = capsys.readouterr()
    assert "interactive console" in shown.err
    assert "vault composition refused" not in shown.err
    assert shown.out == ""
