"""The ``key`` and ``secret`` commands of ``ctl``, as plain functions and a small registry.

Owner document: SECURITY.md SC-D03 (3) and (5) (``ctl secret set``: hidden prompt, replaces the
    stored value), DEPLOYMENT_DESKTOP.md DP-03 and DP-W2 (the program generates key pairs locally
    and shows public keys; the user enters key ids and secrets at ``ctl secret set``), GLOSSARY.md
    2.2 (``Ctl``: ``secret set``, ``vault replace``).
Filled in: Phase 2 (AR-P-02, Vault; the first deliverable of Phase 2 is local key generation that
    prints the public key only); the permission note of ``key generate`` follows the key model of
    the Phase 2 follow-up of 2026-10-10 (answer "Key model 2026-10-10").

Where it runs. The satellite ``trader_ctl`` may import neither ``trader`` (AR-R-01) nor
``cryptography`` or ``win32cred`` (AR-B-01-NOCRED), so these functions live in the core package.
Until ``AdminApi`` exists (Phase 5) they run in-process: ``python -m trader.admin.vault <group>
<command> ...`` (see ``__main__``), or any caller that builds a ``CommandContext`` and calls
``run_command``. When ``AdminApi`` arrives, ``ctl`` forwards the same verbs over ADMIN and these
functions are the core-side handlers (SC-D03 (3): ``ctl`` forwards the value to ``Vault`` and keeps
nothing).

Commands (``command_registry`` lists them):

    key generate <label>      create an Ed25519 key pair; print the PUBLIC key only
    key public <label>        print the public key (PEM) again
    key list                  labels, status and SHA-256 fingerprints; shows no secret and fetches
                              none through the Vault (see KeyManager for the Windows limit)
    key set-id <label>        store the exchange's API key id with the pair, at a hidden prompt
    key verify <label>        check that the stored private key belongs to the stored public key
    key delete <label>        remove a pair after the label is typed back
    secret set <name>         store a secret (exchange HMAC secret, data-source key) at a hidden
                              prompt; replaces an existing value
    secret list               names of the stored secrets; never a value
    secret delete <name>      remove a secret after the name is typed back

Rules every handler follows. A secret is read only through ``Console.read_hidden``. Every line goes
through an ``Emitter`` that masks the values the run has seen. Messages name labels and entry names
after validation and never echo an argument that failed validation (a secret typed into the wrong
place would be printed back). An unexpected exception is reported by its type name only, because
its text could carry a value. Exit codes: 0 done, 1 refused or failed, 2 usage.
"""

import hmac
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, TextIO

from trader.admin.vault.console import Console
from trader.admin.vault.errors import (
    InvalidNameError,
    KeyNotFoundError,
    VaultError,
)
from trader.admin.vault.keypairs import (
    KEY_ENTRY_PREFIX,
    KeyManager,
    KeyStatus,
    KeySummary,
    private_entry,
    record_entry,
    validate_api_key_id,
    validate_label,
)
from trader.admin.vault.scrub import MIN_MASKED_BYTES, Emitter, Masker
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import Vault, printable_name, validate_entry_name
from trader.config.keys import SEC_EXCHANGE_KEY_MODEL
from trader_domain.clock import Clock, utc_datetime_from_ns
from trader_domain.key_model import ExchangeKeyModel

EXIT_OK: Final = 0
EXIT_FAILURE: Final = 1
EXIT_USAGE: Final = 2
# Engineering bound (no document id): refuse a value that is almost certainly a slip of the
# keyboard. The shortest credential this project handles is far longer (Binance: 64 characters).
# It is the floor of the output masker, so that every value accepted here is a value the masker
# keeps, and every value below it is one the masker does not take (it would damage ordinary text).
MIN_SECRET_BYTES: Final = MIN_MASKED_BYTES
COMMAND_WORDS: Final = 2  # "<group> <command>"
TIMESTAMP_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"
CONFIRM_ACTION: Final = "deleting a key or a secret cannot be undone"
"""Starts the refusal printed when a delete is not run at an interactive console (SAFE-01)."""
CLIPBOARD_NOTE: Final = (
    "Copy this PUBLIC key from the container terminal to the exchange. Keep its PEM lines",
    "unchanged, including -----BEGIN and -----END. A Linux redirect must use plain UTF-8/ASCII",
    "without a byte-order mark (BOM); never copy or export the private half (SAFE-09).",
    "On a Windows client, pipe it with '| clip'. Do not save it with '>' in Windows PowerShell:",
    "that client may write a byte-order mark or UTF-16.",
)
"""For the user who is about to put the public key into the exchange's page. ``key generate`` prints
it with the key; ``key public`` prints it on stderr, so that stdout stays the PEM alone (a pipe to
a clipboard client or redirect carries nothing else)."""
_MODEL_FULL: Final = ExchangeKeyModel.SINGLE_KEY_FULL_TRADING.value
_MODEL_FUTURES: Final = ExchangeKeyModel.SINGLE_KEY_FUTURES.value
_MODEL_SEPARATE: Final = ExchangeKeyModel.SEPARATE_READ_TRADE.value
PERMISSION_NOTE: Final = (
    f"Permissions at Binance depend on the key model ({SEC_EXCHANGE_KEY_MODEL.name}). Under every",
    "model withdrawals, internal transfer and portfolio margin must stay OFF.",
    "Until the stored configuration is read (Phase 5) the model in force is the default,",
    f"{_MODEL_FULL}; there is deliberately no command-line switch for it.",
    f"{_MODEL_FULL} (the default): you may keep the permissions",
    "you chose (Enable Reading, Enable Futures, Spot and Margin trading, Margin, Universal",
    "Transfer). Options and FIX API trading are named by no decision: ON is a WARN.",
    f"{_MODEL_FUTURES}: Enable Reading and Enable Futures only.",
    f"{_MODEL_SEPARATE} (the original design): a read key enables",
    "reading only.",
)
"""What to tick at the exchange for the key just made. The model is configuration, not something the
Vault knows, so the note names all three; ``exchange status`` judges the flags by the model in
force."""
# Widths of the columns of ``key list``: label, status, algorithm, created, API key id.
LIST_COLUMNS: Final = (26, 16, 11, 22, 12)

_LOG = logging.getLogger(__name__)


class UsageError(Exception):
    """The arguments do not fit the command. Carries no text: nothing typed is echoed."""


@dataclass(frozen=True)
class CommandContext:
    """What a handler may use. All output goes through ``out`` and ``err``."""

    vault: Vault
    clock: Clock
    console: Console
    out: Emitter
    err: Emitter
    masker: Masker
    keys: KeyManager

    @classmethod
    def create(
        cls,
        vault: Vault,
        clock: Clock,
        console: Console,
        stdout: TextIO,
        stderr: TextIO,
        *,
        masker: Masker | None = None,
    ) -> "CommandContext":
        """Wire a vault, clock, console and two streams into a context with one masker."""
        masker = Masker() if masker is None else masker
        return cls(
            vault=vault,
            clock=clock,
            console=console,
            out=Emitter(stdout, masker),
            err=Emitter(stderr, masker),
            masker=masker,
            keys=KeyManager(vault, clock, secret_observer=masker.add),
        )


@dataclass(frozen=True)
class Command:
    """One entry of the registry."""

    group: str
    name: str
    arguments: str
    summary: str
    handler: Callable[[CommandContext, Sequence[str]], int]


# -- helpers ---------------------------------------------------------------------------------


def _expect(args: Sequence[str], count: int) -> None:
    if len(args) != count:
        raise UsageError


def _failure(ctx: CommandContext, text: str) -> int:
    ctx.err.line(f"error: {text}")
    return EXIT_FAILURE


def _created(clock_ns: int) -> str:
    return utc_datetime_from_ns(clock_ns).strftime(TIMESTAMP_FORMAT)


def _remember(ctx: CommandContext, typed: str) -> None:
    """Hand a hidden entry to the masker before anything is validated or could echo it.

    The trimmed form goes too: ``key set-id`` stores the trimmed text, so that is the value an
    error from the Vault could carry. A blank entry is not a secret and is not registered (a needle
    made of white space would match the padding of ordinary output). The masker itself drops
    entries shorter than its floor, so a slip of the keyboard cannot blank out the message that
    explains the refusal.
    """
    trimmed = typed.strip()
    if not trimmed:
        return
    ctx.masker.add(typed)
    if trimmed != typed:
        ctx.masker.add(trimmed)


def _read_twice(ctx: CommandContext, first_prompt: str, second_prompt: str) -> str | None:
    """Two hidden entries that must agree; both go to the masker. None when they differ."""
    first = ctx.console.read_hidden(first_prompt)
    _remember(ctx, first)
    second = ctx.console.read_hidden(second_prompt)
    _remember(ctx, second)
    if hmac.compare_digest(first.encode("utf-8"), second.encode("utf-8")):
        return first
    return None


def _confirm(ctx: CommandContext, question: str, expected: str) -> bool:
    """Ask for the typed label back. Only a person at a console may answer (SAFE-01).

    A piped answer (``echo binance_read | ... key delete binance_read``) would otherwise delete the
    only copy of a private key with nobody there. This guards against an accidental run; it is not
    a security boundary (see ``trader.admin.vault.console``).
    """
    ctx.console.require_interactive(CONFIRM_ACTION)
    return ctx.console.read_visible(question).strip() == expected


# -- key commands ----------------------------------------------------------------------------


def _key_generate(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 1)
    label = validate_label(args[0])
    generated = ctx.keys.generate(label)
    record = generated.record
    ctx.out.line("Key pair created.")
    ctx.out.line(f"  label:        {record.label}")
    ctx.out.line(f"  algorithm:    {record.algorithm.value}")
    ctx.out.line(f"  created UTC:  {_created(record.created_utc_ns)}")
    ctx.out.line(f"  fingerprint:  {record.fingerprint_sha256}  (SHA-256 of the DER public key)")
    ctx.out.line(f"  private key:  Vault entry {ctx.vault.target_name(private_entry(label))}")
    ctx.out.line()
    ctx.out.line(
        "The private key is in the Vault. It is never printed, exported or written to a file."
    )
    ctx.out.line("Public key (paste all of it, BEGIN and END lines included, into Binance when you")
    ctx.out.line("create a self-generated API key):")
    ctx.out.line()
    for pem_line in generated.public_key_pem.splitlines():
        ctx.out.line(pem_line)
    ctx.out.line()
    ctx.out.line(
        "Format note: this is the PEM SubjectPublicKeyInfo form that 'openssl pkey -pubout'"
    )
    ctx.out.line("writes. It was not checked against Binance's own page in this build; if Binance")
    ctx.out.line("answers 'invalid api public key' (-4057), report it.")
    for permission_line in PERMISSION_NOTE:
        ctx.out.line(permission_line)
    for note_line in CLIPBOARD_NOTE:
        ctx.out.line(note_line)
    ctx.out.line(f"Next, after Binance shows the API key id:  key set-id {label}")
    return EXIT_OK


def _key_public(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 1)
    for pem_line in ctx.keys.public_key_pem(validate_label(args[0])).splitlines():
        ctx.out.line(pem_line)
    for note_line in CLIPBOARD_NOTE:  # stderr: stdout stays the PEM alone
        ctx.err.line(note_line)
    return EXIT_OK


def _row(cells: Sequence[str], fingerprint: str) -> str:
    padded = "".join(cell.ljust(width) for cell, width in zip(cells, LIST_COLUMNS, strict=True))
    return padded + fingerprint


def _summary_row(summary: KeySummary) -> str:
    if summary.algorithm is None or summary.created_utc_ns is None:
        return _row((summary.label, summary.status.value, "-", "-", "-"), "-")
    flag = "set" if summary.api_key_id_set else "not set"
    created = _created(summary.created_utc_ns)
    cells = (summary.label, summary.status.value, summary.algorithm.value, created, flag)
    return _row(cells, summary.fingerprint_sha256 or "-")


def _key_list(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 0)
    summaries = ctx.keys.list_keys()
    if not summaries:
        ctx.out.line("No key pairs are stored.")
        return EXIT_OK
    header = ("LABEL", "STATUS", "ALGORITHM", "CREATED (UTC)", "API KEY ID")
    ctx.out.line(_row(header, "FINGERPRINT (SHA-256 of the DER public key)"))
    for summary in summaries:
        ctx.out.line(_summary_row(summary))
    if any(summary.status is not KeyStatus.OK for summary in summaries):
        ctx.out.line(
            "A status other than OK means the pair is incomplete or damaged: do not use it."
        )
    return EXIT_OK


def _key_set_id(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 1)
    label = validate_label(args[0])
    ctx.keys.record(label)  # fails with KeyNotFoundError before the user types anything
    entered = _read_twice(ctx, "API key id (hidden): ", "Repeat the API key id (hidden): ")
    if entered is None:
        return _failure(ctx, "the two entries differ; nothing was stored")
    api_key_id = entered.strip()
    validate_api_key_id(api_key_id)
    ctx.keys.set_api_key_id(label, api_key_id)
    ctx.out.line(
        f"API key id stored with key pair {label} ({len(api_key_id)} characters). It is not shown."
    )
    return EXIT_OK


def _key_verify(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 1)
    label = validate_label(args[0])
    ctx.keys.verify(label)
    record = ctx.keys.record(label)
    ctx.out.line(
        f"OK: the stored private key of {label} belongs to the stored public key "
        f"(fingerprint {record.fingerprint_sha256})."
    )
    return EXIT_OK


def _key_delete(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 1)
    label = validate_label(args[0])
    # The record is asked first: on the Windows Vault an existence test reads the whole credential
    # (see WindowsVault.exists), and the record holds no secret. The private entry is tested only
    # for a leftover half pair that has no record, which is the case this test exists to clean up.
    present = ctx.vault.exists(record_entry(label)) or ctx.vault.exists(private_entry(label))
    if not present:
        raise KeyNotFoundError(f"no key pair labelled {printable_name(label)}")
    if not _confirm(
        ctx,
        f"This permanently deletes the private key of '{label}' from the Vault. "
        "Type the label to confirm: ",
        label,
    ):
        return _failure(ctx, "not confirmed; nothing was deleted")
    ctx.keys.delete(label)
    ctx.out.line(f"Key pair {label} deleted. Revoke the matching API key at the exchange.")
    return EXIT_OK


# -- secret commands -------------------------------------------------------------------------


def _secret_name(argument: str) -> str:
    name = validate_entry_name(argument)
    if name.startswith(KEY_ENTRY_PREFIX):
        raise InvalidNameError(
            f"invalid secret name: names starting with {KEY_ENTRY_PREFIX} belong to key pairs"
        )
    return name


def _secret_set(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 1)
    name = _secret_name(args[0])
    entered = _read_twice(ctx, "Secret (hidden): ", "Repeat the secret (hidden): ")
    if entered is None:
        return _failure(ctx, "the two entries differ; nothing was stored")
    if entered != entered.strip():
        return _failure(
            ctx, "the value starts or ends with white space; paste it again; nothing was stored"
        )
    if len(entered.encode("utf-8")) < MIN_SECRET_BYTES:
        return _failure(
            ctx, f"the value is shorter than {MIN_SECRET_BYTES} bytes; nothing was stored"
        )
    secret = Secret.from_text(entered)
    del entered
    replaced = ctx.vault.exists(name)
    try:
        ctx.vault.store(name, secret)
        length = secret.byte_length
    finally:
        secret.wipe()
    verb = "Replaced" if replaced else "Stored"
    ctx.out.line(
        f"{verb} secret {name} ({length} bytes) in Vault entry {ctx.vault.target_name(name)}. "
        "It is not shown again."
    )
    ctx.out.line(f'Refer to it in configuration by name only: sec.target.<key> = "{name}".')
    return EXIT_OK


def _secret_list(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 0)
    names = tuple(name for name in ctx.vault.names() if not name.startswith(KEY_ENTRY_PREFIX))
    if not names:
        ctx.out.line("No secrets are stored.")
        return EXIT_OK
    for name in names:
        ctx.out.line(f"{name}  ->  {ctx.vault.target_name(name)}")
    return EXIT_OK


def _secret_delete(ctx: CommandContext, args: Sequence[str]) -> int:
    _expect(args, 1)
    name = _secret_name(args[0])
    if not ctx.vault.exists(name):
        return _failure(ctx, f"no secret named {printable_name(name)}")
    if not _confirm(
        ctx, f"This permanently deletes the secret '{name}'. Type the name to confirm: ", name
    ):
        return _failure(ctx, "not confirmed; nothing was deleted")
    ctx.vault.delete(name)
    ctx.out.line(f"Secret {name} deleted.")
    return EXIT_OK


# -- registry and dispatch -------------------------------------------------------------------


def command_registry() -> Mapping[tuple[str, str], Command]:
    """The commands by ``(group, name)``, read-only."""
    from trader.admin.vault.vault_commands import vault_commands  # noqa: PLC0415

    commands = (
        Command(
            "key",
            "generate",
            "<label>",
            "create an Ed25519 key pair; print the public key",
            _key_generate,
        ),
        Command("key", "public", "<label>", "print the public key (PEM) again", _key_public),
        Command(
            "key", "list", "", "list labels, status and fingerprints (shows no secret)", _key_list
        ),
        Command(
            "key",
            "set-id",
            "<label>",
            "store the API key id with the pair (hidden prompt)",
            _key_set_id,
        ),
        Command(
            "key",
            "verify",
            "<label>",
            "check that the private key matches the public key",
            _key_verify,
        ),
        Command("key", "delete", "<label>", "delete a key pair after confirmation", _key_delete),
        Command(
            "secret", "set", "<name>", "store a secret at a hidden prompt (replaces)", _secret_set
        ),
        Command("secret", "list", "", "list secret names (never values)", _secret_list),
        Command("secret", "delete", "<name>", "delete a secret after confirmation", _secret_delete),
    )
    return MappingProxyType(
        {(command.group, command.name): command for command in (*commands, *vault_commands())}
    )


def usage_lines() -> tuple[str, ...]:
    """The command list, one line each, for a usage message."""
    lines = ["commands:"]
    lines.extend(
        f"  {command.group} {command.name} {command.arguments}".rstrip().ljust(28) + command.summary
        for command in command_registry().values()
    )
    lines.append("Secrets are typed at a hidden prompt; they are never accepted as arguments.")
    return tuple(lines)


def _usage(ctx: CommandContext) -> int:
    for line in usage_lines():
        ctx.err.line(line)
    return EXIT_USAGE


def run_command(ctx: CommandContext, argv: Sequence[str]) -> int:
    """Run ``argv`` (``["key", "generate", "binance_read"]``) and return the exit code.

    Never raises for an ordinary failure and never prints an argument back.
    """
    command = command_registry().get((argv[0], argv[1])) if len(argv) >= COMMAND_WORDS else None
    if command is None:
        return _usage(ctx)
    try:
        code = command.handler(ctx, argv[2:])
    except UsageError:
        return _usage(ctx)
    except InvalidNameError as error:
        ctx.err.line(f"error: {error}")
        code = EXIT_USAGE
    except VaultError as error:
        code = _failure(ctx, str(error))
    except (EOFError, KeyboardInterrupt):
        from trader.admin.vault.production import VaultCommandContext  # noqa: PLC0415

        message = (
            "input ended; vault outcome is unverified; inspect status before retry"
            if type(ctx) is VaultCommandContext
            else "input ended; nothing was changed"
        )
        code = _failure(ctx, message)
    except Exception as error:  # noqa: BLE001
        # Deliberate catch-all at the boundary: the text of an unexpected exception could carry a
        # value, so only its type name is shown or logged.
        _LOG.error(
            "command %s %s failed with %s", command.group, command.name, type(error).__name__
        )
        code = _failure(ctx, f"unexpected {type(error).__name__}; no detail is shown")
    _LOG.info("command %s %s finished with exit code %s", command.group, command.name, code)
    return code
