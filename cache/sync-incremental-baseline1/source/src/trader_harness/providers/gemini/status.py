"""agy's L0 probe as the status report the runner sends core (brain plan B6, Phase 8).

agy has no status command (``AGY_SPEC.status_parser`` is NONE): the runner (Phase 6; R12 of the
P78-2 design) runs only ``agy --version`` through attestd and the IMAGE helper as ai-agy and hands
its standard output here, with the tree digest the helper verified. This module binds the L0
parsers (``brain_cli.version_of``, ``version_reason``) to the pinned ``agy_cli`` spec and builds
the ``ProviderStatusReport`` of ``status.report``:

* no version text: not installed; a version text that is not agy's form: CLI_ERROR; no tree
  digest: not installed either (an unpinned tree passes no static probe, brain plan 3.1);
* another version than the pin: VERSION_MISMATCH, which disables the provider until a person acts;
* signed in: always UNKNOWN (``None``), never a guess; UNKNOWN is never a pass (brain plan 6).

Its M§80 status is ``brain_status.probe_display``, which can never be Connected for agy: only the
canary decides (``brain_status.canary_display`` over ``brain_canary.parse_canary``), and a
signed-out agy shows itself during a call (CAPTURED s10/s11: NOT_SIGNED_IN, Authentication
Required).

No process, no file, no environment and no clock: the caller passes the text, the digest and the
time it observed them.
"""

from typing import Final

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import version_of, version_reason
from trader_domain.brain_specs import AGY_SPEC
from trader_domain.brain_wire import BrainReason, ProviderStatusReport

PROVIDER: Final = ProviderId.AGY_CLI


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
    observed_utc_ns: int,
) -> ProviderStatusReport:
    """The ``status.report`` of one agy probe (``version_text``: what ``agy --version`` wrote,
    ``None`` when the binary did not run).

    Raises:
        pydantic.ValidationError: an argument the wire refuses (an account id, a digest or a time
            that is not of its form).
    """
    if version_text is None:
        return _not_installed(account_id, None, observed_utc_ns)
    version = version_of(AGY_SPEC, version_text)
    if version is None:
        return _not_installed(account_id, BrainReason.CLI_ERROR, observed_utc_ns)
    if tree_sha256 is None:
        return _not_installed(account_id, None, observed_utc_ns)
    version_refusal = version_reason(AGY_SPEC, version_text)
    return ProviderStatusReport(
        provider_id=PROVIDER,
        account_id=account_id,
        installed=True,
        cli_version=version,
        tree_sha256=tree_sha256,
        version_ok=version_refusal is None,
        signed_in=None,
        auth_method=None,
        reason=version_refusal,
        observed_utc_ns=observed_utc_ns,
    )
