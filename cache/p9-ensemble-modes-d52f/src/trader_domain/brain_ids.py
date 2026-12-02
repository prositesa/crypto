"""The brain's deterministic ids: cycles, predictions, episodes, decisions, labels, calls (L0).

"Which id does this cycle, this forecast, this discussion, this decision, this label or this call
get, so that a restart, a replay or a second process gives the SAME id and never a duplicate?"
Every id here is content-addressed: a prefix, then the first 26 Crockford base32 characters of the
SHA-256 of a small canonical object (``canonical_json.content_id``, the formula GLOSSARY 2.13
uses for ``opportunity_id`` and ``trade_intent_id``). The object always carries ``v`` (the id
scheme version) and the fields that make the thing unique, by name. Only text and integers enter
the hash, never a float, a clock reading, a counter of the process, a uuid or a random number
(brain plan section 6: "no random, no uuid; deterministic ids"; mutation M81).

| Id | Prefix | Made from |
|---|---|---|
| ``cycle_id_of`` | ``cyc_`` | the cycle boundary in exchange milliseconds |
| ``canary_scope_id_of`` | ``cyc_`` | purpose PROBE and its durable HUMAN TEST record hash |
| ``prediction_id_of`` | ``prd_`` | cycle, symbol, provider, model, role |
| ``episode_id_of`` | ``epi_`` | cycle, symbol (one discussion per candidate symbol and cycle) |
| ``decision_id_of`` | ``dec_`` | episode (one FINAL decision per discussion) |
| ``label_id_of`` | ``lbl_`` | the labelled prediction or decision, horizon, target version |
| ``request_id_of`` | ``req_`` | cycle or episode, role, provider, round, attempt |

GLOSSARY 2.13 lists ``cyc_``, ``epi_``, ``dec_``, ``req_`` and ``lbl_`` as ULIDs (time plus
random). The brain uses the same prefixes with deterministic bodies instead: the brain plan
(section 6 and task B8, "Deterministic ids mean no duplicates") asks for ids that a replay of the
journal recomputes, and a ULID cannot be recomputed. The account id (``acc_`` + ULID, minted once
by core when the user adds an account, brain plan C5) and the sign-in session id (``sgn_``, minted
by core with ``signin.start``) are not content ids; their shapes are checked here all the same.

``pack_ref_of`` gives the SHORT reference ``pk_`` + the first 16 hex characters of a pack's
SHA-256, the text printed in the prompt and echoed by the answer (brain plan C25); core maps it
back to the full digest.

Owner document: GLOSSARY.md 2.13 (id formats); the brain plan of 2026-10-15, task B1 (ids),
    C12 (two accounts of one provider are one voter, so no id names an account), C24 (one repair
    call at most), C25 (the short pack reference) and section 6 (determinism).
Filled in: the early brain (brain plan task B1, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import re
from dataclasses import dataclass
from typing import Annotated, Final

from pydantic import Field, StrictInt, StrictStr, TypeAdapter, ValidationError

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.canonical_json import CONTENT_ID_CHARS, canonical_sha256, content_id
from trader_domain.exchange_models import Symbol

ID_SCHEME_VERSION: Final = 1
"""The ``v`` of every hashed id object. A change of the inputs of any id is a new version."""

CYCLE_PREFIX: Final = "cyc_"
PREDICTION_PREFIX: Final = "prd_"
EPISODE_PREFIX: Final = "epi_"
DECISION_PREFIX: Final = "dec_"
LABEL_PREFIX: Final = "lbl_"
REQUEST_PREFIX: Final = "req_"
ACCOUNT_PREFIX: Final = "acc_"
SIGNIN_SESSION_PREFIX: Final = "sgn_"
PACK_REF_PREFIX: Final = "pk_"

PACK_REF_HEX_CHARS: Final = 16
"""Brain plan C25: ``pk_<16 hex>``, 64 bits of the pack's SHA-256."""
SHA256_HEX_CHARS: Final = 64
MODEL_ID_MAX_CHARS: Final = 128
"""Engineering bound, no document id: the longest model id kept (real ones have under 40)."""
MAX_ATTEMPT: Final = 1
"""Brain plan C24: the runner never retries; core may send ONE repair call (attempt 1)."""
MAX_ROUND: Final = 3
"""Brain plan C6 and B9: 0 forecast, 1 independent advisors, 2 critiques, 3 the FINAL moderator."""
MAX_INT64: Final = 2**63 - 1
UtcNs = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
"""UTC nanoseconds read from an injected clock by the sender."""
SchemaId = Annotated[
    StrictStr, Field(max_length=64, pattern=r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+){1,7}$")
]
"""An output schema id: ``brain.forecast.v1``."""
"""Engineering bound, no document id: the largest time, horizon or version accepted."""

_CROCKFORD_CLASS: Final = "[0-9A-HJKMNP-TV-Z]"
_ID_BODY: Final = f"{_CROCKFORD_CLASS}{{{CONTENT_ID_CHARS}}}"


def _id_pattern(prefix: str) -> str:
    return f"^{prefix}{_ID_BODY}$"


CYCLE_ID_PATTERN: Final = _id_pattern(CYCLE_PREFIX)
PREDICTION_ID_PATTERN: Final = _id_pattern(PREDICTION_PREFIX)
EPISODE_ID_PATTERN: Final = _id_pattern(EPISODE_PREFIX)
DECISION_ID_PATTERN: Final = _id_pattern(DECISION_PREFIX)
LABEL_ID_PATTERN: Final = _id_pattern(LABEL_PREFIX)
REQUEST_ID_PATTERN: Final = _id_pattern(REQUEST_PREFIX)
ACCOUNT_ID_PATTERN: Final = _id_pattern(ACCOUNT_PREFIX)
SIGNIN_SESSION_ID_PATTERN: Final = _id_pattern(SIGNIN_SESSION_PREFIX)
PACK_REF_PATTERN: Final = f"^{PACK_REF_PREFIX}[0-9a-f]{{{PACK_REF_HEX_CHARS}}}$"
SHA256_PATTERN: Final = f"^[0-9a-f]{{{SHA256_HEX_CHARS}}}$"
MODEL_ID_PATTERN: Final = f"^[\\x21-\\x7e]{{1,{MODEL_ID_MAX_CHARS}}}$"
"""Printable ASCII without white space: ``claude-sonnet-4-5``, ``qwen3.5:2b-q4_K_M``."""

CycleId = Annotated[StrictStr, Field(pattern=CYCLE_ID_PATTERN)]
PredictionId = Annotated[StrictStr, Field(pattern=PREDICTION_ID_PATTERN)]
EpisodeId = Annotated[StrictStr, Field(pattern=EPISODE_ID_PATTERN)]
DecisionId = Annotated[StrictStr, Field(pattern=DECISION_ID_PATTERN)]
LabelId = Annotated[StrictStr, Field(pattern=LABEL_ID_PATTERN)]
RequestId = Annotated[StrictStr, Field(pattern=REQUEST_ID_PATTERN)]
AccountId = Annotated[StrictStr, Field(pattern=ACCOUNT_ID_PATTERN)]
SignInSessionId = Annotated[StrictStr, Field(pattern=SIGNIN_SESSION_ID_PATTERN)]
PackRef = Annotated[StrictStr, Field(pattern=PACK_REF_PATTERN)]
Sha256Hex = Annotated[StrictStr, Field(pattern=SHA256_PATTERN)]
ModelId = Annotated[StrictStr, Field(pattern=MODEL_ID_PATTERN)]

_SYMBOL: Final = TypeAdapter(Symbol)
_CYCLE: Final = re.compile(CYCLE_ID_PATTERN)
_EPISODE: Final = re.compile(EPISODE_ID_PATTERN)
_PREDICTION: Final = re.compile(PREDICTION_ID_PATTERN)
_DECISION: Final = re.compile(DECISION_ID_PATTERN)
_SHA256: Final = re.compile(SHA256_PATTERN)
_MODEL: Final = re.compile(MODEL_ID_PATTERN)


def _whole(value: object, low: int, high: int, name: str) -> int:
    """``value`` if it is a plain ``int`` (never a ``bool``) in ``low..high``; else ValueError."""
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")
    return value


def _matching(value: object, *patterns: re.Pattern[str], name: str) -> str:
    if isinstance(value, str) and any(pattern.fullmatch(value) for pattern in patterns):
        return value
    raise ValueError(f"{name} is not a well-formed id")


def _symbol(value: object) -> str:
    try:
        return str(_SYMBOL.validate_python(value))
    except ValidationError:
        raise ValueError("symbol is not a valid exchange symbol") from None


def _provider(value: object) -> str:
    if not isinstance(value, ProviderId):
        raise TypeError("provider must be a ProviderId member")
    return value.value


def _role(value: object) -> str:
    if not isinstance(value, Role):
        raise TypeError("role must be a Role member")
    return value.value


def cycle_id_of(boundary_exch_ms: int) -> str:
    """The id of the brain cycle whose boundary is ``boundary_exch_ms`` (exchange time, ms).

    Raises:
        ValueError: the boundary is not a non-negative 64-bit integer.
    """
    boundary = _whole(boundary_exch_ms, 0, MAX_INT64, "boundary_exch_ms")
    return content_id(CYCLE_PREFIX, {"v": ID_SCHEME_VERSION, "boundary_exch_ms": boundary})


def canary_scope_id_of(admin_record_hash: str) -> str:
    """A PROBE scope from its durable HUMAN trigger, never a market-cycle boundary.

    The existing cycle-shaped field is used without claiming a market cycle or
    adding a CYCLE_STARTED record. Random echo bytes and host time are not IDs.
    """
    trigger = _matching(admin_record_hash, _SHA256, name="admin_record_hash")
    return content_id(
        CYCLE_PREFIX,
        {"v": ID_SCHEME_VERSION, "purpose": "PROBE", "admin_record_hash": trigger},
    )


def signin_canary_scope_id_of(admin_record_hash: str) -> str:
    """A one-shot after-signin PROBE scope from its verified HUMAN source hash.

    This is distinct from a manual TEST and asserts no market cycle or readiness.
    The consumer must prove original sign-in lineage; a hash alone is no permit.
    """
    trigger = _matching(admin_record_hash, _SHA256, name="admin_record_hash")
    return content_id(
        CYCLE_PREFIX,
        {
            "v": ID_SCHEME_VERSION,
            "purpose": "PROBE",
            "trigger": "AFTER_SIGNIN",
            "admin_record_hash": trigger,
        },
    )


def prediction_id_of(
    cycle_id: str, symbol: str, provider: ProviderId, model_id: str, role: Role
) -> str:
    """The id of one forecast: one symbol, from one provider's model in one role, in one cycle.

    No account enters the id: two accounts of one provider are ONE voter (brain plan C12), so an
    account switch can neither reset nor duplicate a prediction.

    Raises:
        ValueError: an argument is malformed.
        TypeError: ``provider`` or ``role`` is not a member of its enum.
    """
    fields = {
        "v": ID_SCHEME_VERSION,
        "cycle_id": _matching(cycle_id, _CYCLE, name="cycle_id"),
        "symbol": _symbol(symbol),
        "provider": _provider(provider),
        "model_id": _matching(model_id, _MODEL, name="model_id"),
        "role": _role(role),
    }
    return content_id(PREDICTION_PREFIX, fields)


def episode_id_of(cycle_id: str, symbol: str) -> str:
    """The id of the discussion about ``symbol`` in cycle ``cycle_id`` (at most one per pair).

    Raises:
        ValueError: an argument is malformed.
    """
    fields = {
        "v": ID_SCHEME_VERSION,
        "cycle_id": _matching(cycle_id, _CYCLE, name="cycle_id"),
        "symbol": _symbol(symbol),
    }
    return content_id(EPISODE_PREFIX, fields)


def decision_id_of(episode_id: str) -> str:
    """The id of the FINAL decision of discussion ``episode_id`` (one per discussion).

    Raises:
        ValueError: ``episode_id`` is malformed.
    """
    episode = _matching(episode_id, _EPISODE, name="episode_id")
    fields = {"v": ID_SCHEME_VERSION, "episode_id": episode}
    return content_id(DECISION_PREFIX, fields)


def label_id_of(subject_id: str, horizon_s: int, target_version: int) -> str:
    """The id of the outcome label of a prediction or a decision at one horizon.

    Raises:
        ValueError: ``subject_id`` is not a ``prd_`` or ``dec_`` id, or a number is out of range.
    """
    fields = {
        "v": ID_SCHEME_VERSION,
        "subject_id": _matching(subject_id, _PREDICTION, _DECISION, name="subject_id"),
        "horizon_s": _whole(horizon_s, 1, MAX_INT64, "horizon_s"),
        "target_version": _whole(target_version, 1, MAX_INT64, "target_version"),
    }
    return content_id(LABEL_PREFIX, fields)


def final_label_id_of(subject_id: str, label_kind: str, horizon_s: int, target_version: int) -> str:
    """A hypothetical FINAL event identity; direction and barrier never collide."""
    if type(label_kind) is not str or label_kind not in {"DIRECTION", "BARRIER"}:
        raise ValueError("FINAL label kind is DIRECTION or BARRIER")
    return content_id(
        LABEL_PREFIX,
        {
            "v": ID_SCHEME_VERSION,
            "purpose": "FINAL_HYPOTHETICAL_LABEL",
            "subject_id": _matching(subject_id, _DECISION, name="subject_id"),
            "label_kind": label_kind,
            "horizon_s": _whole(horizon_s, 1, MAX_INT64, "horizon_s"),
            "target_version": _whole(target_version, 1, MAX_INT64, "target_version"),
        },
    )


def request_id_of(
    scope_id: str, role: Role, provider: ProviderId, attempt: int, *, round_no: int = 0
) -> str:
    """The id of one call to one provider: ``attempt`` 0 is the call, 1 its single repair (C24).

    ``scope_id`` is the cycle (a FORECASTER or SCREENER call is one batched call per provider and
    cycle) or the episode (a discussion call); ``round_no`` is the discussion round (0 outside a
    discussion, 1 and 2 for the advisors, 3 for the moderator), because an advisor of round 2 is
    the same provider in the same role as in round 1. A third attempt has no id: the runner never
    retries and core repairs once at most.

    Raises:
        ValueError: an argument is malformed or out of range.
        TypeError: ``role`` or ``provider`` is not a member of its enum.
    """
    fields = {
        "v": ID_SCHEME_VERSION,
        "scope_id": _matching(scope_id, _CYCLE, _EPISODE, name="scope_id"),
        "role": _role(role),
        "provider": _provider(provider),
        "round": _whole(round_no, 0, MAX_ROUND, "round_no"),
        "attempt": _whole(attempt, 0, MAX_ATTEMPT, "attempt"),
    }
    return content_id(REQUEST_PREFIX, fields)


def pack_ref_of(pack_sha256: str) -> str:
    """The short pack reference of brain plan C25: ``pk_`` + the first 16 hex of the digest.

    Raises:
        ValueError: ``pack_sha256`` is not 64 lower-case hex characters.
    """
    digest = _matching(pack_sha256, _SHA256, name="pack_sha256")
    return PACK_REF_PREFIX + digest[:PACK_REF_HEX_CHARS]


# Management identities have their own domain; an mrv_ is never an entry cycle.
MANAGEMENT_REVIEW_PATTERN: Final = _id_pattern("mrv_")
MANAGEMENT_PACK_PATTERN: Final = _id_pattern("mpk_")
ManagementReviewId = Annotated[StrictStr, Field(pattern=MANAGEMENT_REVIEW_PATTERN)]
ManagementPackRef = Annotated[StrictStr, Field(pattern=MANAGEMENT_PACK_PATTERN)]
EvidenceRef = Annotated[StrictStr, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]
"""Opaque producer/evidence DATA references; their spelling grants no ownership."""
_MANAGEMENT_REVIEW: Final = re.compile(MANAGEMENT_REVIEW_PATTERN)


def management_episode_id_of(review_id: str) -> str:
    """A genuine management conversation, independently of entry candidate episodes."""
    return content_id(
        EPISODE_PREFIX,
        {
            "v": 1,
            "scope_kind": "MANAGEMENT",
            "review_id": _matching(review_id, _MANAGEMENT_REVIEW, name="review_id"),
        },
    )


def management_request_id_of(review_id: str, provider: ProviderId, attempt: int = 0) -> str:
    """One explicit FINAL management request; this does not schedule a repair."""
    return content_id(
        REQUEST_PREFIX,
        {
            "v": 1,
            "scope_kind": "MANAGEMENT",
            "review_id": _matching(review_id, _MANAGEMENT_REVIEW, name="review_id"),
            "role": Role.FINAL.value,
            "provider": _provider(provider),
            "attempt": _whole(attempt, 0, MAX_ATTEMPT, "attempt"),
        },
    )


# Current STATUS has a separate full SHA256 operation identity, not a prefixed
# cycle/request id or an authorization token. Existing id formulas stay exact.
_CURRENT_STATUS_ACCOUNT: Final = re.compile(ACCOUNT_ID_PATTERN)
_CURRENT_STATUS_NONCE: Final = re.compile(r"[0-9a-f]{32}")
_CURRENT_STATUS_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_CURRENT_STATUS_DOMAIN: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")


@dataclass(frozen=True, slots=True)
class CurrentStatusOperationData:
    """Closed lineage DATA; construction grants no selection or operation authority."""

    purpose: str
    provider: ProviderId
    account_id: str
    account_add_record_hash: str
    activation_record_hash: str
    context_generation: int
    start_nonce: str
    boot_id: str
    time_namespace: str
    stable_installation_sha256: str


def current_status_operation_id_of(data: CurrentStatusOperationData) -> str:
    """Hash revalidated closed DATA, never a permit, trigger or attempt claim.

    Refresh bytes and issued/expiry times are not inputs. The future native
    owner must select one actual purpose and coalesce repeated notifications.
    """
    if type(data) is not CurrentStatusOperationData:
        raise TypeError("native current STATUS operation DATA required")
    if type(data.purpose) is not str or data.purpose not in {"STARTUP", "VERIFIED_VERSION"}:
        raise ValueError("current STATUS purpose is not supported")
    fields: dict[str, object] = {
        "format": "brain.current-account-status/v1",
        "purpose": data.purpose,
        "provider": _provider(data.provider),
        "context_generation": _whole(data.context_generation, 1, MAX_INT64, "context_generation"),
    }
    for name, value, pattern in (
        ("account_id", data.account_id, _CURRENT_STATUS_ACCOUNT),
        ("account_add_record_hash", data.account_add_record_hash, _SHA256),
        ("activation_record_hash", data.activation_record_hash, _SHA256),
        ("start_nonce", data.start_nonce, _CURRENT_STATUS_NONCE),
        ("boot_id", data.boot_id, _CURRENT_STATUS_BOOT),
        ("time_namespace", data.time_namespace, _CURRENT_STATUS_DOMAIN),
        ("stable_installation_sha256", data.stable_installation_sha256, _SHA256),
    ):
        if type(value) is not str:
            raise ValueError("current STATUS lineage requires native text")
        fields[name] = _matching(value, pattern, name=name)
    return canonical_sha256(fields)
