"""Claude's L0/L1 probe as the status report the runner sends core (brain plan B6, Phase 7).

The runner (Phase 6; R12 of the P78-2 design) runs ``claude --version`` and ``claude auth status``
through attestd and the IMAGE helper as ai-claude and hands their standard output here, with the
tree digest the helper verified. Parsing stays in L0 (``brain_cli.version_of``,
``version_reason``, ``parse_claude_auth_status``); this module binds those parsers to the pinned
``claude_cli`` spec and builds the ``ProviderStatusReport`` of ``status.report``:

* no version text: not installed; a version text that is not Claude's form: CLI_ERROR; no tree
  digest: not installed either (an unpinned tree passes no static probe, brain plan 3.1);
* another version than the pin: VERSION_MISMATCH, which disables the provider until a person acts;
* signed out: NOT_SIGNED_IN; signed in other than through ``claude.ai`` with the first-party API
  (an API key, a key helper, an OAuth token, a third-party provider): AUTH_METHOD_REFUSED
  (mutation M27); a status text that is not that JSON: CLI_ERROR, never a guessed sign-in;
* the version reason comes first: a wrong binary's status is no evidence about the account, so
  its status text is not read and the report's sign-in and method stay UNKNOWN (``None``).

Its M§80 status is ``brain_status.probe_display``. A probe that passed is still Unavailable
(the book's CHECKING) until the canary passes (B6: "L1 status probe, then one canary").

No process, no file, no environment and no clock: the caller passes the texts, the digest and
the time it observed them. The account e-mail and organisation are never read.
"""

from typing import Final

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import parse_claude_auth_status, version_of, version_reason
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import BrainReason, ProviderStatusReport

PROVIDER: Final = ProviderId.CLAUDE_CLI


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
    """The ``status.report`` of one Claude probe.

    ``version_text`` is what ``claude --version`` wrote (``None``: the binary did not run),
    ``status_text`` what ``claude auth status`` wrote (``None``: not run, for example because the
    version was refused; a status text given with a refused version is not read).

    Raises:
        pydantic.ValidationError: an argument the wire refuses (an account id, a digest or a time
            that is not of its form).
    """
    if version_text is None:
        return _not_installed(account_id, None, observed_utc_ns)
    version = version_of(CLAUDE_SPEC, version_text)
    if version is None:
        return _not_installed(account_id, BrainReason.CLI_ERROR, observed_utc_ns)
    if tree_sha256 is None:
        return _not_installed(account_id, None, observed_utc_ns)
    version_refusal = version_reason(CLAUDE_SPEC, version_text)
    status = (
        None
        if status_text is None or version_refusal is not None
        else parse_claude_auth_status(status_text)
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
