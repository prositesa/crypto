"""Private portal account identity from official-shaped metadata (pure L0).

Owner: provider-account-email-plan/ready.json, B11 account tile and P17 FN8.
This display projection is separate from AuthStatus, wire v1 and admission.
It neither opens credentials nor authenticates an account, starts a CLI, reads a
clock, refreshes tokens or calls a model. A trusted future collector must bind
provider/account/context/generation and qualify the installed CLI schema.

The Codex shape is the documented account/read reply with refreshToken:false
(learn.chatgpt.com/docs/app-server), not proof that pinned 0.162.1 implements it
or that app-server is supported for production. No account API is called here.
Claude's official auth-status JSON is the other supported input. Unsupported
sources, including AGY's UI without a qualified parser, remain UNKNOWN.

Only the explicit email field can supply an address. Labels, usernames, token
fields and login homes are never identity sources. Values are hidden from repr;
only an authenticated private portal may consume the explicit email property.
No code in this module grants inference, account switching or release trust.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final, cast

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import parse_claude_auth_status
from trader_domain.brain_ids import ACCOUNT_ID_PATTERN, MAX_INT64, AccountId
from trader_domain.brain_wire import UtcNs
from trader_domain.canonical_json import CanonicalJsonError, loads_strict

MAX_EMAIL_BYTES: Final = 512
"""Display bound from the sealed proposal; not an RFC normalization rule."""
MAX_METADATA_BYTES: Final = 16 * 1024
"""Engineering bound for one metadata reply; no process/output-policy override."""
MAX_CONTEXT_CHARS: Final = 64
_ACCOUNT: Final = re.compile(ACCOUNT_ID_PATTERN)
_CONTEXT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")


class EmailState(StrEnum):
    KNOWN = "KNOWN"
    ABSENT = "ABSENT"
    UNKNOWN = "UNKNOWN"


class IdentitySource(StrEnum):
    CLAUDE_AUTH_STATUS_JSON = "CLAUDE_AUTH_STATUS_JSON"
    CODEX_ACCOUNT_READ = "CODEX_ACCOUNT_READ"
    AGY_OFFICIAL_ACCOUNT_UI = "AGY_OFFICIAL_ACCOUNT_UI"
    UNSUPPORTED = "UNSUPPORTED"


class IdentityReason(StrEnum):
    UNSUPPORTED = "IDENTITY_UNSUPPORTED"
    SOURCE_MISMATCH = "IDENTITY_SOURCE_MISMATCH"
    MALFORMED_METADATA = "IDENTITY_MALFORMED_METADATA"
    UNSUPPORTED_AUTH = "IDENTITY_UNSUPPORTED_AUTH"
    SIGNED_OUT = "IDENTITY_SIGNED_OUT"
    EMAIL_NOT_REPORTED = "IDENTITY_EMAIL_NOT_REPORTED"
    INVALID_EMAIL = "IDENTITY_INVALID_EMAIL"
    RPC_MISMATCH = "IDENTITY_RPC_MISMATCH"
    NO_OBSERVATION = "IDENTITY_NO_OBSERVATION"
    STALE_BINDING = "IDENTITY_STALE_BINDING"
    STALE_OBSERVATION = "IDENTITY_STALE_OBSERVATION"
    REFRESH_FAILED = "IDENTITY_REFRESH_FAILED"


class RefreshState(StrEnum):
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    FAILED = "FAILED"


def _uint(value: object) -> bool:
    return type(value) is int and 0 <= value <= MAX_INT64


def _auth_flag(value: object) -> bool:
    return value is None or type(value) is bool


def _time(value: object) -> None:
    if not _uint(value):
        raise ValueError("IDENTITY_INVALID_TIME")


def _email(value: object) -> bool:
    if type(value) is not str or not value or value.count("@") != 1:
        return False
    local, domain = value.split("@")
    if not local or not domain:
        return False
    try:
        if len(value.encode("utf-8")) > MAX_EMAIL_BYTES:
            return False
    except UnicodeError:
        return False
    return not any(
        character.isspace()
        or character in '<>"'
        or unicodedata.category(character) in {"Cc", "Cf", "Cs"}
        for character in value
    )


@dataclass(frozen=True, slots=True)
class IdentityBinding:
    """Trusted opaque scope; generation advances on refresh/invalidation.

    The future account owner supplies this scope, never the metadata document.
    A probe under trader does not bind a planned ai-* production HOME by itself.
    One in-flight refresh per scope and generation belongs to that future owner.
    """

    provider_id: ProviderId
    account_id: AccountId = field(repr=False)
    context_ref: str = field(repr=False)
    generation: int

    def __post_init__(self) -> None:
        if (
            type(self.provider_id) is not ProviderId
            or type(self.account_id) is not str
            or _ACCOUNT.fullmatch(self.account_id) is None
            or type(self.context_ref) is not str
            or len(self.context_ref) > MAX_CONTEXT_CHARS
            or _CONTEXT.fullmatch(self.context_ref) is None
            or not _uint(self.generation)
        ):
            raise ValueError("IDENTITY_INVALID_BINDING")


def _source_matches(source: IdentitySource, binding: IdentityBinding) -> bool:
    return (
        source is IdentitySource.UNSUPPORTED
        or (
            source is IdentitySource.CLAUDE_AUTH_STATUS_JSON
            and binding.provider_id is ProviderId.CLAUDE_CLI
        )
        or (
            source is IdentitySource.CODEX_ACCOUNT_READ
            and binding.provider_id is ProviderId.CODEX_CLI
        )
        or (
            source is IdentitySource.AGY_OFFICIAL_ACCOUNT_UI
            and binding.provider_id is ProviderId.AGY_CLI
        )
    )


@dataclass(frozen=True, slots=True)
class IdentityObservation:
    """One explicit display observation, never authentication or entitlement proof."""

    binding: IdentityBinding
    auth_reported: bool | None
    email_state: EmailState
    email: str | None = field(repr=False)
    source: IdentitySource
    observed_utc_ns: UtcNs
    reason: IdentityReason | None

    def __post_init__(self) -> None:
        _time(self.observed_utc_ns)
        if (
            type(self.binding) is not IdentityBinding
            or not _auth_flag(self.auth_reported)
            or type(self.email_state) is not EmailState
            or type(self.source) is not IdentitySource
            or not _source_matches(self.source, self.binding)
            or (self.reason is not None and type(self.reason) is not IdentityReason)
        ):
            raise ValueError("IDENTITY_INVALID_OBSERVATION")
        self._consistent()

    def _consistent(self) -> None:
        supported = self.source in {
            IdentitySource.CLAUDE_AUTH_STATUS_JSON,
            IdentitySource.CODEX_ACCOUNT_READ,
        }
        if self.email_state is EmailState.UNKNOWN:
            valid = self.email is None and self.reason is not None
        else:
            valid = supported and self.auth_reported is True and self.reason is None
            if self.email_state is EmailState.KNOWN:
                valid = valid and _email(self.email)
            else:
                valid = (
                    valid
                    and self.email is None
                    and self.source is IdentitySource.CODEX_ACCOUNT_READ
                )
        if self.reason is IdentityReason.SIGNED_OUT:
            valid = valid and self.auth_reported is False
        if not valid:
            raise ValueError("IDENTITY_INVALID_OBSERVATION")


def _unknown(
    binding: IdentityBinding,
    source: IdentitySource,
    observed: UtcNs,
    reason: IdentityReason,
    *,
    auth: bool | None = None,
) -> IdentityObservation:
    return IdentityObservation(binding, auth, EmailState.UNKNOWN, None, source, observed, reason)


def _object(value: object) -> dict[str, object] | None:
    return cast("dict[str, object]", value) if type(value) is dict else None


def _metadata(data: object) -> dict[str, object] | None:
    if type(data) is not bytes or len(data) > MAX_METADATA_BYTES:
        return None
    try:
        return _object(loads_strict(data))
    except (CanonicalJsonError, UnicodeError):
        return None


def _reported_email(
    document: dict[str, object],
    binding: IdentityBinding,
    source: IdentitySource,
    observed: UtcNs,
) -> IdentityObservation:
    if "email" not in document:
        return _unknown(binding, source, observed, IdentityReason.EMAIL_NOT_REPORTED, auth=True)
    value = document["email"]
    if value is None and source is IdentitySource.CODEX_ACCOUNT_READ:
        return IdentityObservation(
            binding,
            auth_reported=True,
            email_state=EmailState.ABSENT,
            email=None,
            source=source,
            observed_utc_ns=observed,
            reason=None,
        )
    if not _email(value):
        return _unknown(binding, source, observed, IdentityReason.INVALID_EMAIL, auth=True)
    return IdentityObservation(
        binding,
        auth_reported=True,
        email_state=EmailState.KNOWN,
        email=cast("str", value),
        source=source,
        observed_utc_ns=observed,
        reason=None,
    )


def _claude(
    data: bytes, document: dict[str, object], binding: IdentityBinding, observed: UtcNs
) -> IdentityObservation:
    source = IdentitySource.CLAUDE_AUTH_STATUS_JSON
    status = parse_claude_auth_status(data.decode("utf-8"))
    if status.signed_in is False:
        return _unknown(binding, source, observed, IdentityReason.SIGNED_OUT, auth=False)
    if status.signed_in is not True or status.reason is not None:
        return _unknown(
            binding, source, observed, IdentityReason.UNSUPPORTED_AUTH, auth=status.signed_in
        )
    return _reported_email(document, binding, source, observed)


def _codex(
    document: dict[str, object], binding: IdentityBinding, observed: UtcNs, request_id: int | None
) -> IdentityObservation:
    source = IdentitySource.CODEX_ACCOUNT_READ
    if type(request_id) is not int or not _uint(request_id):
        raise ValueError("IDENTITY_INVALID_REQUEST")
    if (
        set(document) != {"id", "result"}
        or type(document["id"]) is not int
        or document["id"] != request_id
    ):
        return _unknown(binding, source, observed, IdentityReason.RPC_MISMATCH)
    result = _object(document["result"])
    if (
        result is None
        or type(result.get("requiresOpenaiAuth")) is not bool
        or "account" not in result
    ):
        return _unknown(binding, source, observed, IdentityReason.MALFORMED_METADATA)
    if result["account"] is None and result["requiresOpenaiAuth"] is True:
        return _unknown(binding, source, observed, IdentityReason.SIGNED_OUT, auth=False)
    account = _object(result["account"])
    if (
        result["requiresOpenaiAuth"] is not True
        or account is None
        or account.get("type") != "chatgpt"
    ):
        return _unknown(binding, source, observed, IdentityReason.UNSUPPORTED_AUTH)
    return _reported_email(account, binding, source, observed)


def parse_identity(
    data: bytes,
    *,
    binding: IdentityBinding,
    source: IdentitySource,
    observed_utc_ns: UtcNs,
    request_id: int | None = None,
) -> IdentityObservation:
    """Parse one complete metadata object; no prompt, stream or label inference.

    Claude missing/null email has no documented absence meaning here. Only the
    documented ChatGPT email:null becomes ABSENT. Unsupported UI/provider inputs
    remain UNKNOWN even when they contain a plausible address or signed-in text.
    A Codex reply must match the caller's request id and have one result only.
    """
    _time(observed_utc_ns)
    if type(binding) is not IdentityBinding or type(source) is not IdentitySource:
        raise ValueError("IDENTITY_INVALID_SCOPE")
    if not _source_matches(source, binding):
        return _unknown(
            binding, IdentitySource.UNSUPPORTED, observed_utc_ns, IdentityReason.SOURCE_MISMATCH
        )
    if source in {IdentitySource.UNSUPPORTED, IdentitySource.AGY_OFFICIAL_ACCOUNT_UI}:
        return _unknown(binding, source, observed_utc_ns, IdentityReason.UNSUPPORTED)
    document = _metadata(data)
    if document is None:
        return _unknown(binding, source, observed_utc_ns, IdentityReason.MALFORMED_METADATA)
    if source is IdentitySource.CLAUDE_AUTH_STATUS_JSON:
        return _claude(data, document, binding, observed_utc_ns)
    return _codex(document, binding, observed_utc_ns, request_id)


@dataclass(frozen=True, slots=True)
class IdentityView:
    """Bound private view. Explicit properties are for an owner portal only.

    RUNNING may show the last bound observation with its real timestamp; FAILED
    exposes no old email. Repr never contains the observation's identity value.
    """

    binding: IdentityBinding
    observation: IdentityObservation | None = field(repr=False)
    refresh_state: RefreshState
    reason: IdentityReason | None

    def __post_init__(self) -> None:
        if (
            type(self.binding) is not IdentityBinding
            or type(self.refresh_state) is not RefreshState
            or (self.reason is not None and type(self.reason) is not IdentityReason)
        ):
            raise ValueError("IDENTITY_INVALID_VIEW")
        if self.observation is None:
            if self.reason is None:
                raise ValueError("IDENTITY_INVALID_VIEW")
        elif (
            type(self.observation) is not IdentityObservation
            or self.observation.binding != self.binding
            or self.refresh_state is RefreshState.FAILED
            or self.reason != self.observation.reason
        ):
            raise ValueError("IDENTITY_INVALID_VIEW")

    @property
    def email(self) -> str | None:
        return None if self.observation is None else self.observation.email

    @property
    def email_state(self) -> EmailState:
        return EmailState.UNKNOWN if self.observation is None else self.observation.email_state

    @property
    def auth_reported(self) -> bool | None:
        return None if self.observation is None else self.observation.auth_reported

    @property
    def observed_utc_ns(self) -> UtcNs | None:
        return None if self.observation is None else self.observation.observed_utc_ns


def project_identity(
    current: IdentityBinding,
    observation: IdentityObservation | None,
    *,
    minimum_observed_utc_ns: UtcNs = 0,
    refresh_state: RefreshState = RefreshState.IDLE,
) -> IdentityView:
    """Drop stale scope/generation/time or failed refresh; never reuse other identity.

    The caller supplies time and advances the trusted generation for refreshes,
    account/context changes and sign-out. This function performs no account-book
    mutation or freshness poll. It never changes a voter/provider cardinality.
    """
    _time(minimum_observed_utc_ns)
    if type(current) is not IdentityBinding or type(refresh_state) is not RefreshState:
        raise ValueError("IDENTITY_INVALID_SCOPE")
    if refresh_state is RefreshState.FAILED:
        return IdentityView(current, None, refresh_state, IdentityReason.REFRESH_FAILED)
    if observation is None:
        return IdentityView(current, None, refresh_state, IdentityReason.NO_OBSERVATION)
    if type(observation) is not IdentityObservation:
        raise ValueError("IDENTITY_INVALID_OBSERVATION")
    if observation.binding != current:
        return IdentityView(current, None, refresh_state, IdentityReason.STALE_BINDING)
    if observation.observed_utc_ns < minimum_observed_utc_ns:
        return IdentityView(current, None, refresh_state, IdentityReason.STALE_OBSERVATION)
    return IdentityView(current, observation, refresh_state, observation.reason)
