"""Codex's L0/L1 probe as the status report the runner sends core (brain plan B6 and B13, Phase 8).

The runner (Phase 6; R12 of the P78-2 design) runs ``codex --version`` and ``codex login status``
through attestd and the IMAGE helper as ai-codex and hands their texts here, with the tree digest
the helper verified. ``status_text`` is the STANDARD ERROR of ``codex login status``: O2 CAPTURED
the state line on standard error with standard output empty, exit 0 signed in and exit 1 signed
out, and the runner hands standard error for ``StatusParser.CODEX_LOGIN_STATUS``
(``trader_harness.supervisor.account_control``). Parsing stays in L0 (``brain_cli.version_of``,
``version_reason``, ``parse_codex_login_status``); this module binds those parsers to the pinned
``codex_cli`` spec and builds the ``ProviderStatusReport`` of ``status.report``:

* no version text: not installed; a version text that is not Codex's form (``codex-cli X.Y.Z``):
  CLI_ERROR; no tree digest: not installed either (an unpinned tree passes no static probe, brain
  plan 3.1);
* another version than the pin: VERSION_MISMATCH, which disables the provider until a person acts;
* 'Logged in using ChatGPT': signed in with the method the parser names (``chatgpt``, a ChatGPT
  subscription sign-in, never an API key); 'Not logged in': NOT_SIGNED_IN; both lines together
  (in either order) or any other text: CLI_ERROR with an UNKNOWN sign-in, never a guess;
* the version reason comes first: a wrong binary's status is no evidence about the account, so
  its status text is not read and the report's sign-in and method stay UNKNOWN (``None``).

The probe reads the local sign-in file, not the server: O2 (2026-10-24) saw it report signed in
on the very day a call died on a revoked token (the note of ``parse_codex_login_status``), so the
canary and the anchored call texts are the backstop. Its M§80 status is
``brain_status.probe_display``. A probe that passed is still Unavailable (the book's CHECKING)
until the canary passes (B6: "L1 status probe, then one canary").

No process, no file, no environment and no clock: the caller passes the texts, the digest and
the time it observed them; the only imports are ``typing`` and ``trader_domain``. The account's
e-mail and plan are never read.
"""

from typing import Final

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import parse_codex_login_status, version_of, version_reason
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import BrainReason, ProviderStatusReport

PROVIDER: Final = ProviderId.CODEX_CLI


def _not_installed(
    account_id: str | None, reason: BrainReason | None, observed_utc_ns: int
) -> ProviderStatusReport:
    return ProviderStatusReport(
        provider_id=PROVIDER,
        account_id=account_id,
        installed=False,
        cli_version=None,
        tree_sha256=None,
        version_ok=None,
        signed_in=None,
        auth_method=None,
        reason=reason,
        observed_utc_ns=observed_utc_ns,
    )


def probe_report(
    *,
    account_id: str | None,
    tree_sha256: str | None,
    version_text: str | None,
    status_text: str | None,
    observed_utc_ns: int,
) -> ProviderStatusReport:
    """The ``status.report`` of one Codex probe.

    ``version_text`` is what ``codex --version`` wrote (``None``: the binary did not run),
    ``status_text`` what ``codex login status`` wrote on standard error (``None``: not run, for
    example because the version was refused; a status text given with a refused version is not
    read).

    Raises:
        pydantic.ValidationError: an argument the wire refuses (an account id, a digest or a time
            that is not of its form).
    """
    if version_text is None:
        return _not_installed(account_id, None, observed_utc_ns)
    version = version_of(CODEX_SPEC, version_text)
    if version is None:
        return _not_installed(account_id, BrainReason.CLI_ERROR, observed_utc_ns)
    if tree_sha256 is None:
        return _not_installed(account_id, None, observed_utc_ns)
    version_refusal = version_reason(CODEX_SPEC, version_text)
    status = (
        None
        if status_text is None or version_refusal is not None
        else parse_codex_login_status(status_text)
    )
    status_refusal = None if status is None else status.reason
    return ProviderStatusReport(
        provider_id=PROVIDER,
        account_id=account_id,
        installed=True,
        cli_version=version,
        tree_sha256=tree_sha256,
        version_ok=version_refusal is None,
        signed_in=None if status is None else status.signed_in,
        auth_method=None if status is None else status.auth_method,
        reason=status_refusal if version_refusal is None else version_refusal,
        observed_utc_ns=observed_utc_ns,
    )
