"""No secret value ever appears in stdout, stderr, logs or exception text, on any command path.

A canary is planted in every path that handles a secret: typed at a hidden prompt, passed by mistake
as an argument or as a name, hidden inside the text of an exception raised by the vault underneath,
or (for key pairs) the private key itself. After each scenario the TEXT of everything the run
produced is searched, with the independent renderings of ``tests/unit/vault/support.py``: the value
itself, its base64 (both alphabets, with and without padding), its hex (both cases), its percent
encoding, and any 10-character fragment of those, so a truncated leak is found as well.
"""

import dataclasses
import errno
import io
import logging
import os
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

from tests.unit.vault.support import (
    STEP_1B_NS,
    FakeConsole,
    FaultyVault,
    RunResult,
    canary,
    leaked_fragments,
    run,
)
from tests.unit.vault.test_vault_contract import linux_case
from trader.admin.vault import commands, production
from trader.admin.vault import filevault as file_owner
from trader.admin.vault.commands import CommandContext, run_command
from trader.admin.vault.errors import VaultError, VaultUnavailableError
from trader.admin.vault.keypairs import KeyManager, private_entry
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import Vault
from trader.admin.vault.vaultkey import VaultKey
from trader_domain.clock import ManualClock

RFC_SEED = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
API_KEY_ID = "Ab1" * 21 + "x"


def rfc_key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(RFC_SEED)


RFC_DER = rfc_key().private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())


@dataclass
class Outcome:
    """Everything one scenario produced, and every value that must not be in it."""

    text: list[str] = field(default_factory=list)
    secrets: list[bytes | str] = field(default_factory=list)

    def record(self, result: RunResult) -> RunResult:
        self.text.append(result.everything)
        return result


def key_context(vault: Vault, console: FakeConsole) -> CommandContext:
    """A context whose key source is the RFC key, so the private bytes are known to the test."""
    out, err = io.StringIO(), io.StringIO()
    context = CommandContext.create(vault, ManualClock(STEP_1B_NS), console, out, err)
    return dataclasses.replace(
        context,
        keys=KeyManager(
            vault, context.clock, key_source=rfc_key, secret_observer=context.masker.add
        ),
    )


def run_in(context: CommandContext, argv: list[str]) -> tuple[int, str]:
    code = run_command(context, argv)
    out, err = context.out._stream, context.err._stream
    assert isinstance(out, io.StringIO)
    assert isinstance(err, io.StringIO)
    return code, out.getvalue() + "\n" + err.getvalue()


# -- scenarios ---------------------------------------------------------------------------------


def secret_set_ok() -> Outcome:
    value, outcome = canary(), Outcome()
    outcome.secrets.append(value)
    outcome.record(run(["secret", "set", "fred_api_key"], hidden=[value, value]))
    return outcome


def secret_set_then_list_replace_delete() -> Outcome:
    first, second, outcome = canary("First"), canary("Second"), Outcome()
    outcome.secrets += [first, second]
    vault = InMemoryVault()
    outcome.record(run(["secret", "set", "fred_api_key"], vault=vault, hidden=[first, first]))
    outcome.record(run(["secret", "list"], vault=vault))
    outcome.record(run(["secret", "set", "fred_api_key"], vault=vault, hidden=[second, second]))
    outcome.record(run(["secret", "delete", "fred_api_key"], vault=vault, visible=["fred_api_key"]))
    outcome.record(run(["secret", "list"], vault=vault))
    return outcome


def secret_set_mismatch() -> Outcome:
    first, second, outcome = canary("First"), canary("Second"), Outcome()
    outcome.secrets += [first, second]
    outcome.record(run(["secret", "set", "fred_api_key"], hidden=[first, second]))
    return outcome


def secret_set_with_white_space() -> Outcome:
    value, outcome = " " + canary(), Outcome()
    outcome.secrets.append(value.strip())
    outcome.record(run(["secret", "set", "fred_api_key"], hidden=[value, value]))
    return outcome


def secret_set_too_short() -> Outcome:
    outcome = Outcome()
    outcome.secrets.append("q7Zk#9")
    outcome.record(run(["secret", "set", "fred_api_key"], hidden=["q7Zk#9", "q7Zk#9"]))
    return outcome


def secret_given_as_an_argument() -> Outcome:
    value, outcome = canary(), Outcome()
    outcome.secrets.append(value)
    outcome.record(run(["secret", "set", "fred_api_key", value], hidden=[value, value]))
    return outcome


def secret_given_as_the_name() -> Outcome:
    value, outcome = canary("Typed-In-The-Wrong-Place-"), Outcome()
    outcome.secrets.append(value)
    for argv in (
        ["secret", "set", value],
        ["secret", "delete", value],
        ["key", "generate", value],
        ["key", "public", value],
        ["key", "set-id", value],
        ["key", "verify", value],
        ["key", "delete", value],
    ):
        outcome.record(run(argv, hidden=[value, value], visible=[value]))
    return outcome


def secret_given_to_an_unknown_command() -> Outcome:
    value, outcome = canary(), Outcome()
    outcome.secrets.append(value)
    for argv in (["reveal", value], ["key", value], ["secret", value, value], [value]):
        outcome.record(run(argv))
    return outcome


def vault_store_raises_with_the_value(error_type: type[Exception]) -> Callable[[], Outcome]:
    def scenario() -> Outcome:
        value, outcome = canary(), Outcome()
        outcome.secrets.append(value)
        vault = FaultyVault(InMemoryVault(), fail={"store": error_type(f"backend said: {value}")})
        outcome.record(run(["secret", "set", "fred_api_key"], vault=vault, hidden=[value, value]))
        return outcome

    return scenario


def vault_exists_raises_with_the_value() -> Outcome:
    value, outcome = canary(), Outcome()
    outcome.secrets.append(value)
    vault = FaultyVault(InMemoryVault(), fail={"exists": ValueError(f"backend said: {value}")})
    outcome.record(run(["secret", "set", "fred_api_key"], vault=vault, hidden=[value, value]))
    return outcome


def input_ends_after_the_first_entry() -> Outcome:
    value, outcome = canary(), Outcome()
    outcome.secrets.append(value)
    outcome.record(run(["secret", "set", "fred_api_key"], hidden=[value]))
    return outcome


def key_generate_and_the_whole_life_of_a_pair() -> Outcome:
    outcome = Outcome()
    vault = InMemoryVault()
    outcome.record(run(["key", "generate", "binance_read"], vault=vault))
    with vault.fetch(private_entry("binance_read")) as private:
        der = private.reveal()
    outcome.secrets += [der, der[-32:]]  # the PKCS#8 structure and the bare 32-byte seed
    outcome.record(run(["key", "generate", "binance_read"], vault=vault))
    outcome.record(run(["key", "public", "binance_read"], vault=vault))
    outcome.record(run(["key", "list"], vault=vault))
    outcome.record(run(["key", "verify", "binance_read"], vault=vault))
    outcome.record(
        run(["key", "set-id", "binance_read"], vault=vault, hidden=[API_KEY_ID, API_KEY_ID])
    )
    outcome.secrets.append(API_KEY_ID)
    outcome.record(run(["key", "list"], vault=vault))
    outcome.record(run(["key", "delete", "binance_read"], vault=vault, visible=["wrong"]))
    outcome.record(run(["key", "delete", "binance_read"], vault=vault, visible=["binance_read"]))
    return outcome


def key_generate_when_the_store_raises_with_the_private_key() -> Outcome:
    outcome = Outcome()
    outcome.secrets += [RFC_DER, RFC_DER[-32:]]
    leaking = f"backend said: {RFC_DER.hex()} {__import__('base64').b64encode(RFC_DER).decode()}"
    vault = FaultyVault(InMemoryVault(), fail={"store": VaultUnavailableError(leaking)})
    context = key_context(vault, FakeConsole())
    _, text = run_in(context, ["key", "generate", "binance_read"])
    outcome.text.append(text)
    return outcome


def key_generate_when_the_read_back_raises_with_the_private_key() -> Outcome:
    outcome = Outcome()
    outcome.secrets += [RFC_DER, RFC_DER[-32:]]
    vault = FaultyVault(
        InMemoryVault(), fail={"fetch": RuntimeError(f"seed {RFC_DER[-32:].hex()}")}
    )
    context = key_context(vault, FakeConsole())
    _, text = run_in(context, ["key", "generate", "binance_read"])
    outcome.text.append(text)
    return outcome


def key_set_id_when_the_store_raises_with_the_id() -> Outcome:
    outcome = Outcome()
    outcome.secrets.append(API_KEY_ID)
    inner = InMemoryVault()
    run(["key", "generate", "binance_read"], vault=inner)
    vault = FaultyVault(inner, fail={"store": VaultUnavailableError(f"backend said {API_KEY_ID}")})
    outcome.record(
        run(["key", "set-id", "binance_read"], vault=vault, hidden=[API_KEY_ID, API_KEY_ID])
    )
    return outcome


def key_set_id_with_an_invalid_id() -> Outcome:
    bad, outcome = canary("not valid ") + "!", Outcome()
    outcome.secrets.append(bad)
    vault = InMemoryVault()
    run(["key", "generate", "binance_read"], vault=vault)
    outcome.record(run(["key", "set-id", "binance_read"], vault=vault, hidden=[bad, bad]))
    return outcome


def key_verify_with_a_foreign_private_key() -> Outcome:
    outcome = Outcome()
    vault = InMemoryVault()
    run(["key", "generate", "first_key"], vault=vault)
    run(["key", "generate", "second_key"], vault=vault)
    with vault.fetch(private_entry("second_key")) as other:
        outcome.secrets.append(other.reveal())
        vault.store(private_entry("first_key"), other)
    outcome.record(run(["key", "verify", "first_key"], vault=vault))
    outcome.record(run(["key", "list"], vault=vault))
    return outcome


def key_verify_with_a_garbage_private_key() -> Outcome:
    outcome = Outcome()
    garbage = canary("garbage-")
    outcome.secrets.append(garbage)
    vault = InMemoryVault()
    run(["key", "generate", "first_key"], vault=vault)
    vault.store(private_entry("first_key"), Secret.from_text(garbage))
    outcome.record(run(["key", "verify", "first_key"], vault=vault))
    return outcome


def a_vault_that_fails_while_listing() -> Outcome:
    value, outcome = canary(), Outcome()
    outcome.secrets.append(value)
    vault = FaultyVault(InMemoryVault(), fail={"names": RuntimeError(f"boom {value}")})
    for argv in (["key", "list"], ["secret", "list"]):
        outcome.record(run(argv, vault=vault))
    return outcome


def an_unexpected_failure_inside_a_handler(monkeypatch: pytest.MonkeyPatch) -> Outcome:
    value, outcome = canary(), Outcome()
    outcome.secrets.append(value)

    def explode(ctx: CommandContext, _args: object) -> int:
        ctx.masker.add(value)
        raise ArithmeticError(f"boom {value}")

    registry = {("key", "explode"): commands.Command("key", "explode", "", "explodes", explode)}
    monkeypatch.setattr(commands, "command_registry", lambda: registry)
    outcome.record(run(["key", "explode"]))
    return outcome


PLAIN_SCENARIOS: dict[str, Callable[[], Outcome]] = {
    "secret-set-ok": secret_set_ok,
    "secret-set-list-replace-delete": secret_set_then_list_replace_delete,
    "secret-set-mismatch": secret_set_mismatch,
    "secret-set-white-space": secret_set_with_white_space,
    "secret-set-too-short": secret_set_too_short,
    "secret-as-argument": secret_given_as_an_argument,
    "secret-as-name": secret_given_as_the_name,
    "secret-to-unknown-command": secret_given_to_an_unknown_command,
    "store-raises-runtime-error": vault_store_raises_with_the_value(RuntimeError),
    "store-raises-os-error": vault_store_raises_with_the_value(OSError),
    "store-raises-vault-error": vault_store_raises_with_the_value(VaultUnavailableError),
    "exists-raises": vault_exists_raises_with_the_value,
    "input-ends": input_ends_after_the_first_entry,
    "key-whole-life": key_generate_and_the_whole_life_of_a_pair,
    "key-generate-store-raises-private": key_generate_when_the_store_raises_with_the_private_key,
    "key-generate-readback-raises-seed": (
        key_generate_when_the_read_back_raises_with_the_private_key
    ),
    "key-set-id-store-raises-id": key_set_id_when_the_store_raises_with_the_id,
    "key-set-id-invalid": key_set_id_with_an_invalid_id,
    "key-verify-foreign-private": key_verify_with_a_foreign_private_key,
    "key-verify-garbage-private": key_verify_with_a_garbage_private_key,
    "names-raises": a_vault_that_fails_while_listing,
}


def assert_no_leak(outcome: Outcome, logs: str, stray_output: str) -> None:
    haystack = "\n".join([*outcome.text, logs, stray_output])
    assert haystack.strip(), "the scenario produced no output at all: it tested nothing"
    assert leaked_fragments(haystack, outcome.secrets) == []


@pytest.mark.parametrize("name", list(PLAIN_SCENARIOS))
def test_no_secret_reaches_stdout_stderr_or_the_log(
    name: str, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    outcome = PLAIN_SCENARIOS[name]()
    assert outcome.secrets, "a scenario without a planted value proves nothing"
    streams = capfd.readouterr()
    assert_no_leak(outcome, caplog.text, streams.out + streams.err)
    assert streams.out == "", "a command wrote to the real stdout instead of through the Emitter"
    assert streams.err == ""


# A VaultError message is trusted to be safe (errors.py), so a scenario in which a rogue vault puts
# the value INTO a VaultError is defended by the Emitter alone. Every other scenario must be clean
# even with the Emitter switched off.
TRUSTED_MESSAGE_SCENARIOS = frozenset(
    {"store-raises-vault-error", "key-generate-store-raises-private", "key-set-id-store-raises-id"}
)


@pytest.mark.parametrize("name", [n for n in PLAIN_SCENARIOS if n not in TRUSTED_MESSAGE_SCENARIOS])
def test_the_commands_are_clean_by_themselves_without_the_masker(
    name: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The first wall: with the second wall (the Emitter's masking) removed, nothing leaks."""
    monkeypatch.setattr(Masker, "mask", lambda _self, text: text)
    caplog.set_level(logging.DEBUG)
    outcome = PLAIN_SCENARIOS[name]()
    assert_no_leak(outcome, caplog.text, "")


def test_the_second_wall_is_what_stops_a_rogue_vault_that_puts_a_value_in_a_vault_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Masker, "mask", lambda _self, text: text)
    outcome = vault_store_raises_with_the_value(VaultUnavailableError)()
    assert leaked_fragments("\n".join(outcome.text), outcome.secrets) != []


def test_no_secret_reaches_the_output_when_a_handler_fails_unexpectedly(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    outcome = an_unexpected_failure_inside_a_handler(monkeypatch)
    assert_no_leak(outcome, caplog.text, "")
    assert "ArithmeticError" in "\n".join(outcome.text)


def test_the_scenarios_really_exercise_the_failure_paths() -> None:
    """The checks above are only worth something if each scenario reaches the path it names."""
    assert "differ" in "\n".join(secret_set_mismatch().text)
    assert "white space" in "\n".join(secret_set_with_white_space().text)
    assert "shorter than" in "\n".join(secret_set_too_short().text)
    assert "invalid" in "\n".join(secret_given_as_the_name().text)
    assert "unexpected RuntimeError" in "\n".join(
        vault_store_raises_with_the_value(RuntimeError)().text
    )
    assert "unexpected OSError" in "\n".join(vault_store_raises_with_the_value(OSError)().text)
    assert "unexpected ValueError" in "\n".join(vault_exists_raises_with_the_value().text)
    assert "nothing was changed" in "\n".join(input_ends_after_the_first_entry().text)
    assert "BEGIN PUBLIC KEY" in "\n".join(key_generate_and_the_whole_life_of_a_pair().text)
    assert "invalid API key id" in "\n".join(key_set_id_with_an_invalid_id().text)
    assert "does not belong" in "\n".join(key_verify_with_a_foreign_private_key().text)
    assert "unexpected RuntimeError" in "\n".join(a_vault_that_fails_while_listing().text)
    text = "\n".join(key_generate_when_the_store_raises_with_the_private_key().text)
    assert "***" in text, "the vault's own error text reached the Emitter and was masked there"


def test_the_leak_check_itself_can_fail() -> None:
    """Planted leak, every kind: the checker must report it (it is not a rubber stamp)."""
    value = canary()
    outcome = Outcome(text=["fine"], secrets=[value])
    for leaky in (
        value,
        value.encode().hex(),
        value.encode().hex().upper(),
        __import__("base64").b64encode(value.encode()).decode(),
        __import__("base64").urlsafe_b64encode(value.encode()).decode().rstrip("="),
        value[5:25],  # a truncated copy
    ):
        with pytest.raises(AssertionError):
            assert_no_leak(outcome, f"log line {leaky} end", "")


# -- exception text at the level of the API -----------------------------------------------------


def test_no_exception_raised_by_the_api_carries_a_value() -> None:
    value = canary()
    raised: list[BaseException] = []

    def attempt(call: Callable[[], object]) -> None:
        try:
            call()
        except Exception as error:  # noqa: BLE001
            raised.append(error)

    vault = InMemoryVault()
    manager = KeyManager(vault, ManualClock(STEP_1B_NS))
    manager.generate("binance_read")
    attempt(lambda: Secret(value))  # type: ignore[arg-type]
    attempt(lambda: Secret(b""))
    attempt(lambda: vault.store(value, Secret.from_text(value)))
    attempt(lambda: vault.fetch(value))
    attempt(lambda: vault.fetch("no_such_entry"))
    attempt(lambda: manager.generate(value))
    attempt(lambda: manager.generate("binance_read"))
    attempt(lambda: manager.record(value))
    attempt(lambda: manager.set_api_key_id("binance_read", value + " bad"))
    attempt(lambda: manager.set_api_key_id(value, API_KEY_ID))
    attempt(lambda: manager.verify("nothing_here"))
    attempt(lambda: manager.signer("nothing_here"))
    wiped = Secret.from_text(value)
    wiped.wipe()
    attempt(wiped.reveal)
    attempt(lambda: vault.store("some_entry", wiped))
    vault.store("key_broken_meta", Secret.from_text(value))
    attempt(lambda: manager.record("broken"))
    assert len(raised) >= 12
    for error in raised:
        rendered = "\n".join([str(error), repr(error), "".join(traceback.format_exception(error))])
        assert leaked_fragments(rendered, [value]) == [], type(error).__name__
        assert isinstance(error, (VaultError, TypeError)), type(error).__name__


# -- the same complete command flow, against the native production composition --------------------


def test_the_whole_flow_on_the_native_file_vault_leaks_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    case = linux_case(tmp_path, "trader")
    with VaultKey(bytes(range(32))) as master:
        master_text = master.render_text()
    reader, writer = os.pipe()
    try:
        os.write(writer, f"current={master_text}\nnext=\n".encode("ascii"))
    finally:
        os.close(writer)
    monkeypatch.setattr(production, "VAULT_DIRECTORY", str(case.directory))
    composed = production.production_vault(case.clock, key_fd=reader)
    real_vault: Vault = composed.vault

    def run(
        argv: Sequence[str],
        *,
        vault: Vault,
        hidden: Sequence[str] = (),
        visible: Sequence[str] = (),
    ) -> RunResult:
        assert vault is composed.vault
        console = FakeConsole(hidden=list(hidden), visible=list(visible))
        out, err = io.StringIO(), io.StringIO()
        context = production.create_context(composed, console, out, err)
        assert context.masker is composed.masker
        code = run_command(context, list(argv))
        assert code == 0
        return RunResult(code, out.getvalue(), err.getvalue(), context, console)

    caplog.set_level(logging.DEBUG)
    outcome = Outcome()
    value = canary()
    outcome.secrets += [value, API_KEY_ID, master_text, bytes(range(32))]
    outcome.record(run(["secret", "set", "fred_api_key"], vault=real_vault, hidden=[value, value]))
    outcome.record(run(["key", "generate", "binance_read"], vault=real_vault))
    with real_vault.fetch(private_entry("binance_read")) as private:
        der = private.reveal()
    outcome.secrets += [der, der[-32:]]
    outcome.record(
        run(["key", "set-id", "binance_read"], vault=real_vault, hidden=[API_KEY_ID, API_KEY_ID])
    )
    outcome.record(run(["key", "list"], vault=real_vault))
    outcome.record(run(["key", "public", "binance_read"], vault=real_vault))
    outcome.record(run(["key", "verify", "binance_read"], vault=real_vault))
    outcome.record(run(["secret", "list"], vault=real_vault))
    assert "BEGIN PUBLIC KEY" in "\n".join(outcome.text)
    assert_no_leak(outcome, caplog.text, "")
    outcome.record(
        run(["key", "delete", "binance_read"], vault=real_vault, visible=["binance_read"])
    )
    outcome.record(
        run(["secret", "delete", "fred_api_key"], vault=real_vault, visible=["fred_api_key"])
    )
    assert real_vault.names() == ()
    assert_no_leak(outcome, caplog.text, "")


@pytest.mark.parametrize("write_fails", [False, True], ids=["stored", "native-write-refused"])
def test_native_file_flow_masks_delivered_master_and_private_material_on_success_and_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
    write_fails: bool,
) -> None:
    case = linux_case(tmp_path, "trader")
    with VaultKey(bytes(range(32))) as master:
        master_text = master.render_text()
    reader, writer = os.pipe()
    try:
        os.write(writer, f"current={master_text}\nnext=\n".encode("ascii"))
    finally:
        os.close(writer)
    monkeypatch.setattr(production, "VAULT_DIRECTORY", str(case.directory))
    composed = production.production_vault(case.clock, key_fd=reader)
    out, err = io.StringIO(), io.StringIO()
    context = production.create_context(composed, FakeConsole(), out, err)
    context = dataclasses.replace(
        context,
        keys=KeyManager(
            composed.vault, case.clock, key_source=rfc_key, secret_observer=context.masker.add
        ),
    )
    before = (case.directory / "vault.tv1").read_bytes()

    def refused(_fd: int, _data: object) -> int:
        raise OSError(errno.EIO, f"synthetic foreign frame {master_text} {RFC_DER.hex()}")

    if write_fails:
        monkeypatch.setattr(file_owner, "_w_write", refused)
    caplog.set_level(logging.DEBUG)
    code = run_command(context, ["key", "generate", "native_read"])
    assert code == (1 if write_fails else 0)
    if write_fails:
        assert "STORAGE_UNAVAILABLE" in err.getvalue()
        assert (case.directory / "vault.tv1").read_bytes() == before
        assert not case.vault.exists(private_entry("native_read"))
    else:
        assert "BEGIN PUBLIC KEY" in out.getvalue()
        assert case.vault.exists(private_entry("native_read"))
    context.out.line(f"registered master positive control: {master_text}")
    context.err.line(master_text)
    assert "***" in out.getvalue()
    assert err.getvalue().splitlines()[-1] == "***"
    outcome = Outcome(
        text=[out.getvalue(), err.getvalue()],
        secrets=[master_text, bytes(range(32)), RFC_DER, RFC_DER[-32:]],
    )
    streams = capfd.readouterr()
    assert_no_leak(outcome, caplog.text, streams.out + streams.err)
    assert streams.out == streams.err == ""
