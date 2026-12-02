"""What a provider's CLI said: output parsers, the call classifier and the sign-in reader (L0).

"Given the bytes a CLI wrote and how its process ended, did the call give an answer, and if not,
why?" The runner in the trader-brain container (task B6) feeds every finished call through this
module and sends core only the result: an answer text (still to be validated by
``brain_outputs.parse_output``) or a ``BrainReason``. Raw output is never logged or forwarded.

* ``parse_claude_stream`` reads Claude Code's ``stream-json`` events: the init event (tools, MCP
  servers, model, API key source, CLI version), tool calls, ``rate_limit_event``,
  ``system/api_retry``, and the one ``result`` event (``structured_output``, ``is_error``,
  usage, ``total_cost_usd``). ``parse_agy_envelope`` reads agy's single JSON envelope.
  ``parse_codex_stream`` reads Codex's ``exec --json`` lines (brain plan B13): the item events
  are the lockdown surface (only agent_message, reasoning and error items may appear; any other
  item type, known or not, is recorded as a tool use), and the last completed ``agent_message``
  text of the one ``turn.completed``/``turn.failed`` final event is the schema answer. Codex's
  success and schema streams are CAPTURED (O2 case2/case3 of 2026-10-24, S01/S02); it fails
  closed outside that documented item model. ``parse_grok_envelope`` reads the one captured Grok
  envelope, taking its answer only from ``structuredOutput`` and keeping no cost estimate.
  All four give a
  ``StreamParse``. Every line is strict JSON: numbers with a fraction are ``Decimal`` (never a
  float), ``NaN`` and a duplicate key are refused, nesting is judged before parsing. The answer
  is ONLY ``structured_output``: the ``result`` or ``response`` text is never parsed for an answer
  (mutation M04; O2 agy s02 carried a schema-violating answer in ``response``).
* ``classify`` turns a finished call into ``Classification(reason, quota_until_utc_ns,
  detail_code)``. Evidence order (brain plan B5): structured fields first, then the provider's
  anchored string table (``brain_specs.ErrorText``), then the exit code. Unknown is CLI_ERROR,
  never a guessed QUOTA or sign-in. An answer counts only when the process exited 0, the final
  event says success (``is_error`` false: O2 claude s10 had subtype "success" with ``is_error``
  true), ``structured_output`` is an object and the lockdown holds (mutations M01 to M04).
* ``parse_claude_auth_status`` reads ``claude auth status``: only ``authMethod`` ``claude.ai`` is
  accepted; an API key, a key helper, an OAuth token or a third-party provider is
  AUTH_METHOD_REFUSED (mutation M27). ``parse_codex_login_status`` reads ``codex login status``:
  "Logged in using ChatGPT" (O2 case1) is signed in, "Not logged in" (O2 case1b) NOT_SIGNED_IN,
  both CAPTURED and each only as the one anchored state line: both lines together, or neither,
  is CLI_ERROR, never a guessed sign-in.
* ``parse_reset`` reads "resets 3:45pm" (the next 15:45 UTC: the child runs with TZ=UTC) and
  "resets Mon 12:00am"; what it cannot read is ``None`` and the caller backs off from 30 minutes,
  doubling up to 6 hours (``quota_backoff_s``).
* ``strip_terminal`` removes CSI, OSC and charset escapes and keeps OSC-8 link targets;
  ``extract_login`` reads a sign-in screen: an https URL on an allowed host (anything else is
  refused, mutation M61), the device code, the paste prompt, a password prompt (refused by the
  runner, mutation M68) and token-shaped text.

Owner document: the brain plan of 2026-10-15, task B5 (CLI output parsers) and task B13 (the
    ChatGPT provider), section 5.2
    (invocation and lockdown), C13 and C24 (QUOTA, no retry), C17 (sign-in in a PTY), section 6
    (fail closed), mutations M01 to M04, M27, M31, M61, M68; the O2 captures of 2026-10-15
    (``.cache/brain-design/captures/{claude,agy,codex}``, CAPTURED); code.claude.com/docs/en/errors
    (DOC, the texts of ``brain_specs.CLAUDE_ERROR_TEXTS``).
Filled in: the early brain (brain plan task B5, 2026-10-15), Stage A.

Pure L0: no I/O, no clock read (the caller passes ``now_utc``), no process.
"""

import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NamedTuple
from urllib.parse import urlsplit

from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_specs import (
    ErrorText,
    LoginKind,
    OutputKind,
    ProviderSpec,
    StatusParser,
    spec_of,
)
from trader_domain.brain_wire import (
    MAX_OUTPUT_JSON_BYTES,
    MAX_URL_CHARS,
    BrainReason,
    CallUsage,
)
from trader_domain.canonical_json import MAX_NESTING, nesting_depth
from trader_domain.exchange_models import to_decimal

MAX_STDOUT_CHARS: Final = 4 * 1024 * 1024
"""Brain plan 5.2: stdout is capped at 4 MiB; a longer text is OUTPUT_TOO_LARGE."""
MAX_FAILURE_TEXT_CHARS: Final = 2000
"""Engineering bound, no document id: the failure text kept for the anchored table."""
MAX_NAME_CHARS: Final = 64
"""Engineering bound, no document id: a tool, server or model name as it is kept."""
MAX_RESET_HORIZON: Final = timedelta(days=8)
"""Engineering bound, no document id: the longest vendor window is one week, so a reset more than
8 days ahead is a misreading and is treated as unknown."""
QUOTA_BACKOFF_FIRST_S: Final = 1800
QUOTA_BACKOFF_MAX_S: Final = 21_600
"""Brain plan B5: without a reset time the caller backs off from 30 minutes, doubling to 6 hours."""
MAX_INT64: Final = 2**63 - 1
NS_PER_SECOND: Final = 1_000_000_000

_HORIZON_S: Final = int(MAX_RESET_HORIZON.total_seconds())
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
_ONE_MICROSECOND: Final = timedelta(microseconds=1)
_NS_PER_MICROSECOND: Final = 1000
_AUTHENTICATION_FAILED: Final = "authentication_failed"
_OVERLOADED_STATUS: Final = 529
_RATE_LIMIT_REJECTED: Final = "rejected"
_SUCCESS_SUBTYPE: Final = "success"
_AGY_SUCCESS: Final = "SUCCESS"
_MAX_TURNS_SUBTYPE: Final = "error_max_turns"
_NO_KEY_SOURCE: Final = "none"
_SYNTHETIC_MODEL: Final = "<synthetic>"
_NOT_OBJECT: Final = "not_object"
_TOO_LARGE: Final = "too_large"
_HTTPS: Final = "https"
_HTTPS_PORT: Final = 443
_KILL_SIGNALS: Final = frozenset({1, 2, 9, 15})
"""SIGHUP, SIGINT, SIGKILL, SIGTERM: someone stopped the process (no crash)."""
_TIMEOUT_EXITS: Final = frozenset({124, 137, 143})
"""timeout(1), 128 + SIGKILL, 128 + SIGTERM: the process was stopped from outside."""
_SPAWN_EXITS: Final = frozenset({126, 127})
"""POSIX shells and env(1): the program could not be executed or was not found."""
_AM_PM_HOURS: Final = 12
_LAST_HOUR: Final = 23
_LAST_MINUTE: Final = 59
_DAYS_PER_WEEK: Final = 7

# --- terminal text --------------------------------------------------------------------------------

_OSC: Final = r"(?:\x1b\]|\x9d)(?P<osc>[^\x07\x1b\x9c]*)(?:\x07|\x1b\\|\x9c)"
_STRING_SEQUENCE: Final = r"(?:\x1b[PX^_]|[\x90\x98\x9e\x9f])[^\x1b\x9c]*(?:\x1b\\|\x9c)"
_CSI: Final = r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]"
_CHARSET: Final = r"\x1b[()*+\-./][ -~]"
_OTHER_ESCAPE: Final = r"\x1b[ -/]*[0-~]"
_TERMINAL: Final = re.compile(f"{_OSC}|{_STRING_SEQUENCE}|{_CSI}|{_CHARSET}|{_OTHER_ESCAPE}")
_CONTROL: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_OSC_LINK: Final = "8;"
_OSC_LINK_FIELDS: Final = 3
"""An OSC-8 hyperlink opens with ``8;<params>;<target>``."""

# --- anchored texts and sign-in screens -----------------------------------------------------------

_ERROR_PREFIX: Final = re.compile(r"(?i)^(?:(?:api\s+)?error:\s*)+")
_URL_CANDIDATE: Final = re.compile(
    r"(?i)\b(?:[a-z][a-z0-9+.-]{0,15}://|javascript:|vbscript:|data:)[^\s<>\"'`]+"
)
_URL_TRAILING: Final = ".,;:!?)]}'\""
_TOKEN_PREFIXED: Final = re.compile(
    r"\bsk-[A-Za-z0-9_-]{8,}|\beyJ[A-Za-z0-9_-]{6,}|\b(?:gh[opsu]_|github_pat_)[A-Za-z0-9_]{8,}"
    r"|\bya29\.[A-Za-z0-9._-]{8,}|\bAIza[A-Za-z0-9_-]{8,}|\bxai-[A-Za-z0-9_-]{8,}"
)
_LONG_RUN: Final = re.compile(r"[A-Za-z0-9+/_=-]{40,}")
_DIGIT: Final = re.compile(r"[0-9]")
_LOWER: Final = re.compile(r"[a-z]")
_UPPER: Final = re.compile(r"[A-Z]")
_PASSWORD_PROMPT: Final = re.compile(
    r"(?i)\b(?:password|passphrase)s?\b"
    "|كلمة المرور"
    "|كلمة السر"
)
"""English "password" or "passphrase" as a whole word (or its plural; "passwordless" is not one),
or the Arabic words for a password (brain plan B6)."""
_CODE_CHARS: Final = re.compile(r"[^A-Za-z0-9_.:-]")
_CODE_START: Final = re.compile(r"^[^A-Za-z0-9]+")

# --- reset times ----------------------------------------------------------------------------------

_RESET_CLAUSE: Final = re.compile(r"(?i)\bresets?\b(?:\s+at)?\s+(?P<when>[^\n·|]{1,80})")
_IN_DELTA: Final = re.compile(
    r"(?i)in\s+(?:(?P<h>\d{1,3})\s*h(?:ours?|rs?)?)?\s*(?:(?P<m>\d{1,4})\s*m(?:in(?:ute)?s?)?)?"
)
_CLOCK_TIME: Final = re.compile(
    r"(?i)(?:(?P<wd>mon|tue|wed|thu|fri|sat|sun)[a-z]{0,6}\.?,?\s+)?"
    r"(?:(?P<mon>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]{0,6}\.?\s+"
    r"(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s+(?:at\s+)?)?"
    r"(?P<hh>\d{1,2})(?::(?P<mm>\d{2}))?\s*(?P<ampm>[ap]\.?m\.?)?"
    r"(?:\s*\((?P<tz>[^)]{1,40})\)|\s+(?P<tz2>utc|gmt|z))?"
)
_UTC_NAMES: Final = frozenset({"utc", "etc/utc", "gmt", "etc/gmt", "z", "utc+0", "utc+00:00"})
_WEEKDAYS: Final = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_MONTHS: Final = (
    "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
)  # fmt: skip

# --- Claude auth status ---------------------------------------------------------------------------

ACCEPTED_AUTH_METHODS: Final = frozenset({"claude.ai"})
"""Brain plan B5: only the claude.ai subscription sign-in is accepted (C17)."""
REFUSED_AUTH_METHODS: Final = frozenset({"api_key", "api_key_helper", "oauth_token", "third_party"})
"""Brain plan B5, named for the reader; every method outside ``ACCEPTED_AUTH_METHODS`` is refused
(an unknown one included)."""
_FIRST_PARTY: Final = "firstParty"
_CLAUDE_PLANS: Final[Mapping[str, VendorPlan]] = MappingProxyType(
    {
        "free": VendorPlan.CLAUDE_FREE,
        "pro": VendorPlan.CLAUDE_PRO,
        "max": VendorPlan.CLAUDE_MAX,
        "team": VendorPlan.CLAUDE_TEAM,
        "enterprise": VendorPlan.CLAUDE_ENTERPRISE,
    }
)


# --- strict JSON ----------------------------------------------------------------------------------


class ParseFault(StrEnum):
    """Why a CLI's standard output could not be read as its provider's format."""

    EMPTY = "EMPTY"
    TOO_LARGE = "TOO_LARGE"
    NOT_JSON = "NOT_JSON"
    TOO_DEEP = "TOO_DEEP"
    NOT_OBJECT = "NOT_OBJECT"
    BAD_EVENT = "BAD_EVENT"
    NO_FINAL = "NO_FINAL"
    TWO_FINALS = "TWO_FINALS"


class _StrictJsonError(ValueError):
    def __init__(self, fault: ParseFault) -> None:
        super().__init__(fault.value)
        self.fault = fault


def _refuse_constant(text: str) -> object:
    del text
    raise _StrictJsonError(ParseFault.NOT_JSON)


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _StrictJsonError(ParseFault.NOT_JSON)
    return result


def _decoder() -> json.JSONDecoder:
    return json.JSONDecoder(
        parse_float=Decimal, parse_constant=_refuse_constant, object_pairs_hook=_unique_pairs
    )


def _first_object(text: str) -> tuple[dict[str, object], str]:
    """The first strict JSON object of ``text`` and the text after it.

    Strict: fractions are ``Decimal``, ``NaN`` and ``Infinity`` and a duplicate key are refused,
    and nesting deeper than ``MAX_NESTING`` is refused before the (recursive) parser runs.
    """
    if nesting_depth(text) > MAX_NESTING:
        raise _StrictJsonError(ParseFault.TOO_DEEP)
    try:
        value, end = _decoder().raw_decode(text)
    except _StrictJsonError:
        raise
    except (ValueError, RecursionError):
        raise _StrictJsonError(ParseFault.NOT_JSON) from None
    if not isinstance(value, dict):
        raise _StrictJsonError(ParseFault.NOT_OBJECT)
    return value, text[end:]


def _strict_object(text: str) -> dict[str, object]:
    """``text`` as exactly one strict JSON object (white space around it allowed)."""
    value, rest = _first_object(text.strip())
    if rest.strip():
        raise _StrictJsonError(ParseFault.NOT_JSON)
    return value


def _json_text(value: object) -> str:
    """Compact ASCII JSON of a strictly parsed value, keeping key order and number text."""
    if isinstance(value, dict):
        items = (f"{json.dumps(key)}:{_json_text(item)}" for key, item in value.items())
        return "{" + ",".join(items) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_json_text(item) for item in value) + "]"
    if isinstance(value, bool | str) or value is None:
        return json.dumps(value, ensure_ascii=True)
    if isinstance(value, int | Decimal):
        return str(value)
    raise TypeError(f"no JSON text for {type(value).__name__}")


def _text(obj: Mapping[str, object], key: str) -> str | None:
    value = obj.get(key)
    return value if isinstance(value, str) else None


def _count(obj: Mapping[str, object], key: str) -> int | None:
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_INT64:
        return None
    return value


def _flag(obj: Mapping[str, object], key: str) -> bool | None:
    value = obj.get(key)
    return value if isinstance(value, bool) else None


def _mapping(obj: Mapping[str, object], key: str) -> dict[str, object] | None:
    value = obj.get(key)
    return value if isinstance(value, dict) else None


def _items(obj: Mapping[str, object], key: str) -> list[object] | None:
    value = obj.get(key)
    return value if isinstance(value, list) else None


def _name(value: object) -> str:
    """A name as it is kept: text cut to ``MAX_NAME_CHARS``; anything else is ``?``."""
    return value[:MAX_NAME_CHARS] if isinstance(value, str) and value else "?"


def _cost(value: object) -> Decimal | None:
    """A CLI's cost estimate in USD, or ``None`` (a redacted, negative or odd value)."""
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return None
    try:
        amount = to_decimal(value)
    except ValueError:
        return None
    return amount if amount >= 0 else None


def code_of(*parts: str) -> str:
    """A detail code for ``BrainCallResult.detail_code``: the parts joined by ``:``, restricted to
    letters, digits, ``_ . : -``, starting with a letter or digit, at most 64 characters."""
    text = _CODE_START.sub("", _CODE_CHARS.sub("_", ":".join(parts)))
    return (text or "unknown")[:MAX_NAME_CHARS]


# --- the parse of one call's output ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StreamParse:
    """What one call's standard output said (Claude's events or agy's envelope).

    ``structured_output_json`` is the ONLY answer text: the compact JSON of native
    ``structured_output`` (number text and key order kept, ASCII), or the one original assistant
    text of a prepared EXTRACT decoder for Core validation. ``failure_text`` (the result or
    error text of a
    final event that is not a success) feeds the anchored table only and is never parsed.
    ``init_unreported`` names, in order, each lockdown field (``tools``, ``mcp_servers``) that an
    init event left out or gave as something other than a list: the lockdown is then unproven, and
    an unproven lockdown is a breach (``lockdown_fault``; UNKNOWN is never PASS).
    """

    provider: ProviderId
    fault: ParseFault | None
    fault_line: int | None
    finals: int
    final_ok: bool
    final_subtype: str | None
    failure_text: str | None
    structured_output_json: str | None
    structured_fault: str | None
    init_seen: bool
    init_unreported: tuple[str, ...]
    tools: tuple[str, ...]
    mcp_servers: tuple[str, ...]
    tool_uses: tuple[str, ...]
    denied_actions: tuple[str, ...]
    api_key_source: str | None
    auth_error: str | None
    cli_version: str | None
    model_reported: str | None
    rate_limit_status: str | None
    rate_limit_resets_at_s: int | None
    api_error_statuses: tuple[int, ...]
    num_turns: int | None
    usage: CallUsage


_NO_USAGE: Final = CallUsage(
    input_tokens=None,
    cached_input_tokens=None,
    output_tokens=None,
    reasoning_tokens=None,
    cost_usd_estimate=None,
)


@dataclass(slots=True)
class _Reading:
    """The parse being built (local to one parser call)."""

    provider: ProviderId
    fault: ParseFault | None = None
    fault_line: int | None = None
    finals: int = 0
    final_ok: bool = False
    final_subtype: str | None = None
    failure_text: str | None = None
    structured_output_json: str | None = None
    structured_fault: str | None = None
    init_seen: bool = False
    init_unreported: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    mcp_servers: list[str] = field(default_factory=list)
    tool_uses: list[str] = field(default_factory=list)
    denied_actions: list[str] = field(default_factory=list)
    api_key_source: str | None = None
    auth_error: str | None = None
    cli_version: str | None = None
    model_reported: str | None = None
    rate_limit_status: str | None = None
    rate_limit_resets_at_s: int | None = None
    api_error_statuses: list[int] = field(default_factory=list)
    num_turns: int | None = None
    usage: CallUsage = _NO_USAGE

    def refuse(self, fault: ParseFault, line: int | None) -> None:
        if self.fault is None:
            self.fault = fault
            self.fault_line = line

    def frozen(self) -> StreamParse:
        return StreamParse(
            provider=self.provider,
            fault=self.fault,
            fault_line=self.fault_line,
            finals=self.finals,
            final_ok=self.final_ok,
            final_subtype=self.final_subtype,
            failure_text=self.failure_text,
            structured_output_json=self.structured_output_json,
            structured_fault=self.structured_fault,
            init_seen=self.init_seen,
            init_unreported=tuple(self.init_unreported),
            tools=tuple(self.tools),
            mcp_servers=tuple(self.mcp_servers),
            tool_uses=tuple(self.tool_uses),
            denied_actions=tuple(self.denied_actions),
            api_key_source=self.api_key_source,
            auth_error=self.auth_error,
            cli_version=self.cli_version,
            model_reported=self.model_reported,
            rate_limit_status=self.rate_limit_status,
            rate_limit_resets_at_s=self.rate_limit_resets_at_s,
            api_error_statuses=tuple(self.api_error_statuses),
            num_turns=self.num_turns,
            usage=self.usage,
        )


def _failure_text(*parts: str | None) -> str | None:
    text = "\n".join(part for part in parts if part)
    return strip_terminal(text)[:MAX_FAILURE_TEXT_CHARS] if text else None


def _take_structured(reading: _Reading, final: Mapping[str, object]) -> None:
    """``structured_output`` of a final event: the one place an answer is read."""
    if "structured_output" not in final:
        return
    structured = final["structured_output"]
    if not isinstance(structured, dict):
        reading.structured_fault = _NOT_OBJECT
        return
    text = _json_text(structured)
    if len(text) > MAX_OUTPUT_JSON_BYTES:
        reading.structured_fault = _TOO_LARGE
        return
    reading.structured_output_json = text


# --- Claude stream-json ---------------------------------------------------------------------------


def _claude_usage(final: Mapping[str, object]) -> CallUsage:
    """Tokens of the call: input counts fresh, cache-written and cache-read input together."""
    usage = _mapping(final, "usage") or {}
    details = _mapping(usage, "output_tokens_details") or {}
    fresh = _count(usage, "input_tokens")
    written = _count(usage, "cache_creation_input_tokens") or 0
    cached = _count(usage, "cache_read_input_tokens")
    total = None if fresh is None else min(fresh + written + (cached or 0), MAX_INT64)
    return CallUsage(
        input_tokens=total,
        cached_input_tokens=cached,
        output_tokens=_count(usage, "output_tokens"),
        reasoning_tokens=_count(details, "thinking_tokens"),
        cost_usd_estimate=_cost(final.get("total_cost_usd")),
    )


def _on_init(reading: _Reading, event: Mapping[str, object]) -> None:
    """The init event: the lockdown proof (brain plan 5.2: it must report ``tools`` and
    ``mcp_servers``, both lists). A field left out or of another type is recorded as unreported,
    never read as an empty list; every entry of a list counts, a nameless one as ``?``."""
    reading.init_seen = True
    tools = _items(event, "tools")
    servers = _items(event, "mcp_servers")
    fields = (("tools", tools), ("mcp_servers", servers))
    reading.init_unreported.extend(key for key, items in fields if items is None)
    reading.tools.extend(_name(tool) for tool in tools or [])
    for server in servers or []:
        named = _text(server, "name") if isinstance(server, dict) else server
        reading.mcp_servers.append(_name(named))
    reading.api_key_source = _text(event, "apiKeySource")
    reading.cli_version = _text(event, "claude_code_version")
    model = _text(event, "model")
    if model:
        reading.model_reported = _name(model)


def _on_system(reading: _Reading, event: Mapping[str, object]) -> None:
    subtype = _text(event, "subtype")
    if subtype == "init":
        _on_init(reading, event)
    elif subtype == "api_retry":
        status = _count(event, "error_status")
        if status is not None:
            reading.api_error_statuses.append(status)


def _on_assistant(reading: _Reading, event: Mapping[str, object]) -> None:
    error = _text(event, "error")
    if error:
        reading.auth_error = _name(error)
    message = _mapping(event, "message") or {}
    model = _text(message, "model")
    if model and model != _SYNTHETIC_MODEL and reading.model_reported is None:
        reading.model_reported = _name(model)
    for block in _items(message, "content") or []:
        if isinstance(block, dict) and (_text(block, "type") or "").endswith("tool_use"):
            reading.tool_uses.append(_name(block.get("name")))


def _on_rate_limit(reading: _Reading, event: Mapping[str, object]) -> None:
    info = _mapping(event, "rate_limit_info") or {}
    reading.rate_limit_status = _text(info, "status")
    reading.rate_limit_resets_at_s = _count(info, "resetsAt")


def _on_result(reading: _Reading, event: Mapping[str, object], line: int) -> None:
    reading.finals += 1
    if reading.finals > 1:
        reading.refuse(ParseFault.TWO_FINALS, line)
        return
    subtype = _text(event, "subtype")
    is_error = _flag(event, "is_error")
    reading.final_subtype = subtype
    reading.final_ok = is_error is False and subtype == _SUCCESS_SUBTYPE
    errors = [item for item in _items(event, "errors") or [] if isinstance(item, str)]
    if not reading.final_ok:
        reading.failure_text = _failure_text(_text(event, "result"), *errors)
    _take_structured(reading, event)
    status = _count(event, "api_error_status")
    if status is not None:
        reading.api_error_statuses.append(status)
    reading.num_turns = _count(event, "num_turns")
    reading.usage = _claude_usage(event)
    models = _mapping(event, "modelUsage") or {}
    if reading.model_reported is None and models:
        reading.model_reported = _name(next(iter(models)))


def _on_claude_event(reading: _Reading, event: Mapping[str, object], line: int) -> None:
    kind = event.get("type")
    if not isinstance(kind, str):
        reading.refuse(ParseFault.BAD_EVENT, line)
    elif kind == "system":
        _on_system(reading, event)
    elif kind == "assistant":
        _on_assistant(reading, event)
    elif kind == "rate_limit_event":
        _on_rate_limit(reading, event)
    elif kind == "result":
        _on_result(reading, event, line)


def parse_claude_stream(lines: Iterable[str]) -> StreamParse:
    """Read Claude Code's ``--output-format stream-json`` (one JSON event per line).

    The first fault stops the reading: a line that is not one strict JSON object, an event
    without a text ``type``, a second ``result`` event, more than ``MAX_STDOUT_CHARS``, or no
    ``result`` at all. Unknown event types are skipped (the stream grows new kinds).
    """
    reading = _Reading(ProviderId.CLAUDE_CLI)
    size = 0
    seen = False
    for number, raw in enumerate(lines, start=1):
        size += len(raw) + 1
        if size > MAX_STDOUT_CHARS:
            reading.refuse(ParseFault.TOO_LARGE, number)
            break
        line = raw.strip()
        if not line:
            continue
        seen = True
        try:
            event = _strict_object(line)
        except _StrictJsonError as error:
            reading.refuse(error.fault, number)
            break
        _on_claude_event(reading, event, number)
        if reading.fault is not None:
            break
    if not seen:
        reading.refuse(ParseFault.EMPTY, None)
    elif reading.finals == 0:
        reading.refuse(ParseFault.NO_FINAL, None)
    return reading.frozen()


# --- agy JSON envelope ----------------------------------------------------------------------------


def _agy_usage(envelope: Mapping[str, object]) -> CallUsage:
    usage = _mapping(envelope, "usage") or {}
    return CallUsage(
        input_tokens=_count(usage, "input_tokens"),
        cached_input_tokens=_count(usage, "cache_read_tokens"),
        output_tokens=_count(usage, "output_tokens"),
        reasoning_tokens=_count(usage, "thinking_tokens"),
        cost_usd_estimate=None,
    )


def _agy_rest_fault(rest: str) -> ParseFault:
    """A second envelope after the first is TWO_FINALS; any other trailing text is NOT_JSON."""
    try:
        _first_object(rest)
    except _StrictJsonError:
        return ParseFault.NOT_JSON
    return ParseFault.TWO_FINALS


def _on_agy_envelope(reading: _Reading, envelope: Mapping[str, object]) -> None:
    status = _text(envelope, "status")
    if status is None:
        reading.refuse(ParseFault.BAD_EVENT, 1)
        return
    reading.finals = 1
    reading.final_subtype = status
    reading.final_ok = status == _AGY_SUCCESS
    if not reading.final_ok:
        reading.failure_text = _failure_text(_text(envelope, "error"))
    _take_structured(reading, envelope)
    for denied in _items(envelope, "denied_actions") or []:
        action = _text(denied, "action") if isinstance(denied, dict) else denied
        reading.denied_actions.append(_name(action))
    reading.num_turns = _count(envelope, "num_turns")
    reading.usage = _agy_usage(envelope)


def parse_agy_envelope(text: str) -> StreamParse:
    """Read agy's ``--output-format json``: exactly one strict JSON object with a ``status``.

    The ``response`` text is never read for an answer: O2 s02 shows agy answering a schema it was
    given with ``status`` SUCCESS and a schema-violating object in ``response`` (agy does not
    enforce the schema; core's validator does, on ``structured_output`` only). The
    ``denied_actions`` agy reports (tool requests its strict permission mode refused) are kept.
    """
    reading = _Reading(ProviderId.AGY_CLI)
    body = text.strip()
    if not body:
        reading.refuse(ParseFault.EMPTY, None)
    elif len(text) > MAX_STDOUT_CHARS:
        reading.refuse(ParseFault.TOO_LARGE, None)
    else:
        try:
            envelope, rest = _first_object(body)
        except _StrictJsonError as error:
            reading.refuse(error.fault, 1)
        else:
            if rest.strip():
                reading.refuse(_agy_rest_fault(rest.strip()), None)
            else:
                _on_agy_envelope(reading, envelope)
    return reading.frozen()


# --- codex JSONL events ---------------------------------------------------------------------------

_CODEX_ITEM_EVENTS: Final = frozenset({"item.started", "item.updated", "item.completed"})
_CODEX_OK_ITEMS: Final = frozenset({"agent_message", "reasoning", "error"})
"""The only item types a locked-down codex call may show (brain plan B13, the O2 kit verdicts: a
run whose output shows a tool call is always a failure); command_execution, file_change,
mcp_tool_call and web_search are named breaches, and any OTHER type fails closed the same way."""
_CODEX_COMPLETED: Final = "turn.completed"
_CODEX_FAILED: Final = "turn.failed"
_NOT_JSON: Final = "not_json"


def _codex_usage(event: Mapping[str, object]) -> CallUsage:
    """Tokens of the turn: the ``turn.completed`` usage object, its key names CAPTURED in O2
    case2/case3 of 2026-10-24 (corpus S01, S02); ``cache_write_input_tokens`` is not read."""
    usage = _mapping(event, "usage") or {}
    return CallUsage(
        input_tokens=_count(usage, "input_tokens"),
        cached_input_tokens=_count(usage, "cached_input_tokens"),
        output_tokens=_count(usage, "output_tokens"),
        reasoning_tokens=_count(usage, "reasoning_output_tokens"),
        cost_usd_estimate=None,
    )


def _on_codex_item(reading: _Reading, item: object) -> None:
    """One ``item.*`` event: the lockdown surface of a codex call (brain plan B13).

    An item whose ``type`` is not agent_message, reasoning or error — or an item event without a
    readable type — is recorded as a tool use, so ``lockdown_fault`` breaches the call whether the
    item merely started or completed (the runner's live watch sees the same lines)."""
    mapping = item if isinstance(item, dict) else {}
    item_type = _text(mapping, "type")
    if item_type not in _CODEX_OK_ITEMS:
        reading.tool_uses.append(_name(item_type))
    elif item_type == "error":
        reading.failure_text = _failure_text(reading.failure_text, _text(mapping, "message"))


def _on_codex_event(reading: _Reading, event: Mapping[str, object], line: int) -> str | None:
    """Fold one codex event into the reading; the answer candidate it carries, if any."""
    kind = event.get("type")
    candidate: str | None = None
    if not isinstance(kind, str):
        reading.refuse(ParseFault.BAD_EVENT, line)
    elif kind in _CODEX_ITEM_EVENTS:
        item = event.get("item")
        _on_codex_item(reading, item)
        is_answer = (
            kind == "item.completed"
            and isinstance(item, dict)
            and _text(item, "type") == "agent_message"
        )
        if is_answer and isinstance(item, dict):
            candidate = _text(item, "text")
    elif kind == "error":
        reading.failure_text = _failure_text(reading.failure_text, _text(event, "message"))
    elif kind in (_CODEX_COMPLETED, _CODEX_FAILED):
        reading.finals += 1
        if reading.finals > 1:
            reading.refuse(ParseFault.TWO_FINALS, line)
        else:
            reading.final_subtype = "completed" if kind == _CODEX_COMPLETED else "failed"
            reading.final_ok = kind == _CODEX_COMPLETED
            if not reading.final_ok:
                # O2 case2 (2026-10-24, CAPTURED): turn.failed carries ``error`` as an OBJECT
                # with a ``message`` text; tolerate a bare text too (never seen).
                error = _mapping(event, "error") or {}
                reading.failure_text = _failure_text(
                    reading.failure_text,
                    _text(error, "message"),
                    _text(event, "error"),
                    _text(event, "message"),
                )
            reading.usage = _codex_usage(event)
    return candidate  # an unknown event type is skipped (the stream grows new kinds)


def _take_codex_answer(reading: _Reading, text: str) -> None:
    """The last completed ``agent_message`` text: with ``--output-schema`` it IS the answer object
    (CAPTURED: O2 case2/case3 of 2026-10-24, corpus S01/S02), so it must strict-parse as one JSON
    object; anything else fails closed (``structured_fault``), never a guess from free text."""
    try:
        answer = _strict_object(strip_terminal(text))
    except _StrictJsonError as error:
        reading.structured_fault = (
            _NOT_OBJECT if error.fault is ParseFault.NOT_OBJECT else _NOT_JSON
        )
        return
    compact = _json_text(answer)
    if len(compact) > MAX_OUTPUT_JSON_BYTES:
        reading.structured_fault = _TOO_LARGE
        return
    reading.structured_output_json = compact


def parse_codex_stream(lines: Iterable[str]) -> StreamParse:
    """Read Codex's ``exec --json`` output: one strict JSON event per line (brain plan B13).

    The one final event is ``turn.completed`` (success) or ``turn.failed``; a second final is
    TWO_FINALS and none is NO_FINAL. The answer candidate is the LAST completed agent_message
    text (AMENDMENT 6: no ``-o`` file; attestd reads this stream from its own pipe). Item events
    are watched on sight for the lockdown. The success and schema streams are CAPTURED (O2
    case2/case3 of 2026-10-24, corpus S01/S02); anything outside this item model is refused.
    """
    reading = _Reading(ProviderId.CODEX_CLI)
    answer: str | None = None
    size = 0
    seen = False
    for number, raw in enumerate(lines, start=1):
        size += len(raw) + 1
        if size > MAX_STDOUT_CHARS:
            reading.refuse(ParseFault.TOO_LARGE, number)
            break
        line = raw.strip()
        if not line:
            continue
        seen = True
        try:
            event = _strict_object(line)
        except _StrictJsonError as error:
            reading.refuse(error.fault, number)
            break
        candidate = _on_codex_event(reading, event, number)
        if candidate is not None:
            answer = candidate
        if reading.fault is not None:
            break
    if answer is not None:
        _take_codex_answer(reading, answer)
    if not seen:
        reading.refuse(ParseFault.EMPTY, None)
    elif reading.finals == 0:
        reading.refuse(ParseFault.NO_FINAL, None)
    return reading.frozen()


# --- grok JSON envelope ---------------------------------------------------------------------------

_GROK_END_TURN: Final = "end_turn"
"""The one success stopReason seen (O2 grok 02/02b/02c, CAPTURED).
Anything else is not an answer.
"""


def _grok_usage(envelope: Mapping[str, object]) -> CallUsage:
    """Tokens of the call (O2 grok 02, CAPTURED key names); ``total_cost_usd`` is never kept (the
    corpus forbids captured cost figures, and the value is an estimate)."""
    usage = _mapping(envelope, "usage") or {}
    return CallUsage(
        input_tokens=_count(usage, "input_tokens"),
        cached_input_tokens=_count(usage, "cache_read_input_tokens"),
        output_tokens=_count(usage, "output_tokens"),
        reasoning_tokens=_count(usage, "reasoning_tokens"),
        cost_usd_estimate=None,
    )


def _on_grok_envelope(reading: _Reading, envelope: Mapping[str, object]) -> None:
    """The one grok envelope: the answer is ONLY the ``structuredOutput`` object; ``text`` is the
    same answer as a string and ``thought`` a reasoning summary — neither is ever parsed for an
    answer (O2 grok 02 key list, finding 3)."""
    stop = _text(envelope, "stopReason")
    reading.finals = 1
    reading.final_subtype = stop
    reading.final_ok = stop == _GROK_END_TURN
    if not reading.final_ok:
        reading.failure_text = _failure_text(_text(envelope, "error"))
    if "structuredOutput" in envelope:
        structured = envelope["structuredOutput"]
        if not isinstance(structured, dict):
            reading.structured_fault = _NOT_OBJECT
        else:
            compact = _json_text(structured)
            if len(compact) > MAX_OUTPUT_JSON_BYTES:
                reading.structured_fault = _TOO_LARGE
            else:
                reading.structured_output_json = compact
    reading.num_turns = _count(envelope, "num_turns")
    reading.usage = _grok_usage(envelope)
    models = _mapping(envelope, "modelUsage") or {}
    # The captured envelope attributes one model. Never pick an arbitrary first model
    # when a different shape makes the identity ambiguous.
    if len(models) > 1:
        reading.refuse(ParseFault.BAD_EVENT, 1)
    elif models:
        reading.model_reported = _name(next(iter(models)))


def parse_grok_envelope(text: str) -> StreamParse:
    """Read Grok Build's ``--output-format json``: exactly one strict JSON object (O2 grok 02,
    CAPTURED pretty-printed; a second object is TWO_FINALS). An unsatisfiable schema never
    reaches here: grok hangs (O2 03b), and the runner's outer timeout is the answer (ABSTAIN).
    """
    reading = _Reading(ProviderId.GROK_CLI)
    body = text.strip()
    if not body:
        reading.refuse(ParseFault.EMPTY, None)
    elif len(text) > MAX_STDOUT_CHARS:
        reading.refuse(ParseFault.TOO_LARGE, None)
    else:
        try:
            envelope, rest = _first_object(body)
        except _StrictJsonError as error:
            reading.refuse(error.fault, 1)
        else:
            if rest.strip():
                reading.refuse(_agy_rest_fault(rest.strip()), None)
            else:
                _on_grok_envelope(reading, envelope)
    return reading.frozen()


# --- prepared Kimi/Copilot streams; not selected by the admitted dispatch -------------------------


@dataclass(slots=True)
class _PreparedReading:
    reading: _Reading
    answers: int = 0


def _prepared_answer(state: _PreparedReading, text: object, line: int) -> None:
    if not isinstance(text, str) or not text.strip():
        state.reading.refuse(ParseFault.BAD_EVENT, line)
        return
    state.answers += 1
    if state.answers > 1:
        state.reading.refuse(ParseFault.TWO_FINALS, line)
    else:
        try:
            size = len(text.encode("utf-8"))
        except UnicodeEncodeError:
            state.reading.refuse(ParseFault.BAD_EVENT, line)
            return
        if size > MAX_OUTPUT_JSON_BYTES:
            state.reading.structured_fault = _TOO_LARGE
            return
        # EXTRACT validation belongs to Core's existing brain_outputs boundary. Preserve
        # one assistant text exactly, including a possible single JSON fence; never scrape prose.
        state.reading.structured_output_json = text


def _prepared_tool_calls(reading: _Reading, value: object, *, kimi: bool) -> None:
    calls = value if isinstance(value, list) else [None]
    for item in calls:
        call = item if isinstance(item, dict) else {}
        function = _mapping(call, "function") if kimi else call
        reading.tool_uses.append(_name(None if function is None else function.get("name")))


def _prepared_final(reading: _Reading, line: int) -> bool:
    reading.finals += 1
    if reading.finals > 1:
        reading.refuse(ParseFault.TWO_FINALS, line)
        return False
    return True


def _on_kimi_meta(state: _PreparedReading, event: Mapping[str, object], line: int) -> None:
    reading = state.reading
    kind = event.get("type")
    if kind == "system.version":
        version = _text(event, "version")
        if reading.init_seen or state.answers or not version or len(version) > MAX_NAME_CHARS:
            reading.refuse(ParseFault.BAD_EVENT, line)
        else:
            reading.init_seen = True
            reading.cli_version = version
    elif kind == "session.resume_hint":
        if _prepared_final(reading, line):
            reading.final_ok = True
            reading.final_subtype = "completed"
            if not reading.init_seen or not _text(event, "session_id"):
                reading.refuse(ParseFault.BAD_EVENT, line)
    else:
        # Retry/limit/error text has no observed classifier mapping. In particular, an HTTP
        # status or words in error_message do not invent subscription quota or sign-in facts.
        reading.failure_text = _failure_text(reading.failure_text, _text(event, "error_message"))
        reading.refuse(ParseFault.BAD_EVENT, line)


def _on_kimi_event(state: _PreparedReading, event: Mapping[str, object], line: int) -> None:
    reading = state.reading
    role = event.get("role")
    if role == "tool":
        reading.tool_uses.append("tool_result")
    elif role == "assistant":
        if "tool_calls" in event:
            _prepared_tool_calls(reading, event["tool_calls"], kimi=True)
        if reading.finals:
            reading.refuse(ParseFault.BAD_EVENT, line)
        elif "content" in event:
            _prepared_answer(state, event["content"], line)
        elif "tool_calls" not in event:
            reading.refuse(ParseFault.BAD_EVENT, line)
    elif role == "meta":
        _on_kimi_meta(state, event, line)
    else:
        reading.refuse(ParseFault.BAD_EVENT, line)


def _on_copilot_result(reading: _Reading, event: Mapping[str, object], line: int) -> None:
    if not _prepared_final(reading, line):
        return
    exit_code = _count(event, "exitCode")
    if exit_code is None or not _text(event, "sessionId"):
        reading.refuse(ParseFault.BAD_EVENT, line)
    reading.final_ok = exit_code == 0 and "outcome" not in event
    reading.final_subtype = "completed" if reading.final_ok else "failed"
    usage = _mapping(event, "usage") or {}
    changes = _mapping(usage, "codeChanges")
    if "codeChanges" in usage and changes is None:
        reading.refuse(ParseFault.BAD_EVENT, line)
    for key, value in (changes or {}).items():
        if key in {"linesAdded", "linesRemoved", "filesModified"}:
            if type(value) is not int or value < 0:
                reading.refuse(ParseFault.BAD_EVENT, line)
            elif value > 0:
                reading.tool_uses.append("code_changes")
    # premiumRequests is subscription usage, not a USD cost or a token count.


_COPILOT_NEUTRAL_EVENTS: Final = frozenset(
    {
        "session.start",
        "user.message",
        "assistant.turn_start",
        "assistant.turn_end",
        "assistant.message_start",
        "assistant.message_delta",
        "assistant.reasoning_delta",
    }
)
"""Pinned package emitters; deltas, lifecycle and user echoes never supply the answer."""


def _on_copilot_event(state: _PreparedReading, event: Mapping[str, object], line: int) -> None:
    reading = state.reading
    kind = event.get("type")
    data = _mapping(event, "data") or {}
    if "toolRequests" in data:
        _prepared_tool_calls(reading, data["toolRequests"], kimi=False)
    if isinstance(kind, str) and kind.startswith("tool."):
        reading.tool_uses.append(_name(data.get("toolName", kind)))
    elif kind == "result":
        _on_copilot_result(reading, event, line)
    elif reading.finals:
        reading.refuse(ParseFault.BAD_EVENT, line)
    elif kind == "assistant.message":
        _prepared_answer(state, data.get("content"), line)
        model = _text(data, "model")
        if model is not None:
            if len(model) > MAX_NAME_CHARS or (
                reading.model_reported is not None and reading.model_reported != model
            ):
                reading.refuse(ParseFault.BAD_EVENT, line)
            else:
                reading.model_reported = model
    elif kind == "session.error":
        reading.failure_text = _failure_text(reading.failure_text, _text(data, "message"))
        reading.refuse(ParseFault.BAD_EVENT, line)
    elif isinstance(kind, str) and kind in _COPILOT_NEUTRAL_EVENTS:
        pass  # Neither a lifecycle event, a delta nor a user echo supplies an answer.
    else:
        reading.refuse(ParseFault.BAD_EVENT, line)


def _parse_prepared_stream(
    provider: ProviderId,
    lines: Iterable[str],
    handler: Callable[[_PreparedReading, Mapping[str, object], int], None],
) -> StreamParse:
    state = _PreparedReading(_Reading(provider))
    seen = False
    size = 0
    for number, raw in enumerate(lines, start=1):
        size += len(raw) + 1
        if size > MAX_STDOUT_CHARS:
            state.reading.refuse(ParseFault.TOO_LARGE, number)
            break
        if not raw.strip():
            continue
        seen = True
        try:
            event = _strict_object(raw.strip())
        except _StrictJsonError as error:
            state.reading.refuse(error.fault, number)
        else:
            # Continue readable events after a semantic refusal so later tool events still
            # surface as lockdown, even if malformed/unknown output already prevents an answer.
            handler(state, event, number)
    if not seen:
        state.reading.refuse(ParseFault.EMPTY, None)
    elif not state.reading.finals:
        state.reading.refuse(ParseFault.NO_FINAL, None)
    return state.reading.frozen()


def parse_kimi_stream(lines: Iterable[str]) -> StreamParse:
    """Read prepared Kimi 2.1.1 prompt JSON from its pinned PromptJsonWriter.

    The terminal resume_hint follows successful runNativeTurn; the original process must
    also exit zero. Exactly one assistant text is a candidate. Tool calls/results breach on
    sight. Hook text has the same envelope: launch must exclude hooks before admission.
    This standalone decoder is not registered in parse_stdout or SAFE_BOX.
    """
    return _parse_prepared_stream(ProviderId.KIMI_CLI, lines, _on_kimi_event)


def parse_copilot_stream(lines: Iterable[str]) -> StreamParse:
    """Read prepared Copilot 1.0.95 JSON events and its separate result.exitCode.

    Source: pinned cli-main.js Han/Gan writers; canonical p8-provider-bundles/
    shape-scratch/pinned-stream-shapes-v2.json. No captured runtime success, model identity,
    login or quota is implied. Unknown events refuse; only one completed assistant text
    is retained for Core EXTRACT. This decoder is not registered in the admitted dispatch.
    """
    return _parse_prepared_stream(ProviderId.COPILOT_CLI, lines, _on_copilot_event)


def parse_stdout(provider: ProviderId, text: str) -> StreamParse:
    """The parse of one call's standard output, by the provider's ``output_kind``.

    Raises:
        ValueError: the provider has no spec.
    """
    spec = spec_of(provider)
    if spec.output_kind is OutputKind.CLAUDE_STREAM_JSON:
        return parse_claude_stream(text.splitlines())
    if spec.output_kind is OutputKind.CODEX_JSONL:
        return parse_codex_stream(text.splitlines())
    if spec.output_kind is OutputKind.GROK_JSON_ENVELOPE:
        return parse_grok_envelope(text)
    return parse_agy_envelope(text)


def lockdown_fault(spec: ProviderSpec, parse: StreamParse) -> str | None:
    """The detail code of a lockdown breach, or ``None`` (brain plan 5.2).

    An init event that does not report ``tools`` and ``mcp_servers`` as lists (the lockdown is
    unproven, and UNKNOWN is never PASS: ``init_unreported:<field>``), a tool the init event
    lists, an MCP server, or a tool the model called, outside the spec's ``lockdown_tools``
    (Claude: StructuredOutput only, O2 s01), is a breach.
    """
    if parse.init_unreported:
        return code_of("init_unreported", parse.init_unreported[0])
    extra_tools = [tool for tool in parse.tools if tool not in spec.lockdown_tools]
    if extra_tools:
        return code_of("init_tool", extra_tools[0])
    if parse.mcp_servers:
        return code_of("mcp_server", parse.mcp_servers[0])
    used = [tool for tool in parse.tool_uses if tool not in spec.lockdown_tools]
    return code_of("tool_use", used[0]) if used else None


# --- status and version ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AuthStatus:
    """What a status probe found; ``None`` is UNKNOWN, and UNKNOWN is never a pass."""

    signed_in: bool | None
    auth_method: str | None
    api_provider: str | None
    plan: VendorPlan | None
    reason: BrainReason | None


_UNKNOWN_STATUS: Final = AuthStatus(
    signed_in=None, auth_method=None, api_provider=None, plan=None, reason=None
)


def _auth_reason(
    *, logged_in: bool | None, method: str | None, api: str | None
) -> BrainReason | None:
    if logged_in is None:
        return BrainReason.CLI_ERROR
    if api is not None and api != _FIRST_PARTY:
        return BrainReason.AUTH_METHOD_REFUSED
    if not logged_in:
        return BrainReason.NOT_SIGNED_IN
    return None if method in ACCEPTED_AUTH_METHODS else BrainReason.AUTH_METHOD_REFUSED


def parse_claude_auth_status(text: str) -> AuthStatus:
    """Read ``claude auth status`` (JSON; O2 CAPTURED signed in and signed out).

    Signed in through ``claude.ai`` with the first-party API: no reason. Signed out
    (``loggedIn`` false): NOT_SIGNED_IN. Any other method or a third-party API provider:
    AUTH_METHOD_REFUSED. Text that is not that JSON: CLI_ERROR. E-mail, organisation and account
    names are never read.
    """
    try:
        status = _strict_object(strip_terminal(text))
    except _StrictJsonError:
        return AuthStatus(
            signed_in=None,
            auth_method=None,
            api_provider=None,
            plan=None,
            reason=BrainReason.CLI_ERROR,
        )
    logged_in = _flag(status, "loggedIn")
    method = _text(status, "authMethod")
    api = _text(status, "apiProvider")
    plan = _CLAUDE_PLANS.get((_text(status, "subscriptionType") or "").lower())
    return AuthStatus(
        signed_in=logged_in,
        auth_method=None if method is None else code_of(method),
        api_provider=None if api is None else code_of(api),
        plan=plan if logged_in else None,
        reason=_auth_reason(logged_in=logged_in, method=method, api=api),
    )


_CODEX_SIGNED_IN: Final = "Logged in using ChatGPT"
"""O2 case1 (CAPTURED, codex-cli 0.162.1): the signed-in line of ``codex login status``."""
_CODEX_SIGNED_OUT: Final = "Not logged in"
"""O2 case1b (CAPTURED 2026-10-24): the signed-out line (stderr, exit 1, empty CODEX_HOME)."""
_CODEX_AUTH_METHOD: Final = "chatgpt"
"""The account kind that line proves: a ChatGPT subscription sign-in, never an API key."""


def parse_codex_login_status(text: str) -> AuthStatus:
    """Read ``codex login status`` (O2 CAPTURED: the line is on standard error, standard out
    stays empty; exit 0 signed in, exit 1 signed out; the runner hands this function the status
    command's standard error). Exactly one anchored state line decides: signed in with ChatGPT
    (case1), no reason; signed out (case1b, 2026-10-24), NOT_SIGNED_IN. Both lines, in either
    order, or any other text is UNKNOWN with CLI_ERROR, never a guess. NOTE (O2, 2026-10-24): the
    probe said signed in the very day a call died on a revoked token: it reads the local sign-in
    file, not the server; the L2 canary and the anchored call texts are the backstop. The
    account's e-mail and the plan are never read."""
    lines = _anchored_lines(text)
    signed_in = _CODEX_SIGNED_IN in lines
    signed_out = _CODEX_SIGNED_OUT in lines
    if signed_in and not signed_out:
        return AuthStatus(
            signed_in=True,
            auth_method=_CODEX_AUTH_METHOD,
            api_provider=None,
            plan=None,
            reason=None,
        )
    if signed_out and not signed_in:
        return AuthStatus(
            signed_in=False,
            auth_method=None,
            api_provider=None,
            plan=None,
            reason=BrainReason.NOT_SIGNED_IN,
        )
    return AuthStatus(
        signed_in=None,
        auth_method=None,
        api_provider=None,
        plan=None,
        reason=BrainReason.CLI_ERROR,
    )


_GROK_SIGNED_IN: Final = "You are logged in with grok.com."
"""O2 grok 01 (CAPTURED, grok 1.0.52): the signed-in line of ``grok models``."""
_GROK_SIGNED_OUT: Final = "You are not authenticated."
"""O2 grok s11 (CAPTURED 2026-10-24): the signed-out line of ``grok models`` (exit 0 both ways:
the TEXT carries the state)."""
_GROK_AUTH_METHOD: Final = "grok.com"
"""The account kind the signed-in line proves: a grok.com account sign-in, never an API key."""


def parse_grok_models_status(text: str) -> AuthStatus:
    """Read ``grok models`` (O2 CAPTURED 01 and s11): the state is in the TEXT on standard out
    and the exit code is 0 in both. Signed in with grok.com: no reason. 'You are not
    authenticated.': NOT_SIGNED_IN. Any other text is UNKNOWN with CLI_ERROR, never a guess (the
    binary's 'No cached credentials found' string is UNVERIFIED output and is not used). Two
    conflicting state lines are UNKNOWN too. The account and the model list are never read.
    """
    lines = _anchored_lines(text)
    signed_in = _GROK_SIGNED_IN in lines
    signed_out = _GROK_SIGNED_OUT in lines
    if signed_in and not signed_out:
        return AuthStatus(
            signed_in=True,
            auth_method=_GROK_AUTH_METHOD,
            api_provider=None,
            plan=None,
            reason=None,
        )
    if signed_out and not signed_in:
        return AuthStatus(
            signed_in=False,
            auth_method=None,
            api_provider=None,
            plan=None,
            reason=BrainReason.NOT_SIGNED_IN,
        )
    return AuthStatus(
        signed_in=None,
        auth_method=None,
        api_provider=None,
        plan=None,
        reason=BrainReason.CLI_ERROR,
    )


def parse_status(provider: ProviderId, text: str) -> AuthStatus:
    """The status probe of ``provider``; a provider without a status command is UNKNOWN.

    Raises:
        ValueError: the provider has no spec.
    """
    spec = spec_of(provider)
    if spec.status_parser is StatusParser.CLAUDE_AUTH_STATUS_JSON:
        return parse_claude_auth_status(text)
    if spec.status_parser is StatusParser.CODEX_LOGIN_STATUS:
        return parse_codex_login_status(text)
    if spec.status_parser is StatusParser.GROK_MODELS_STATUS:
        return parse_grok_models_status(text)
    return _UNKNOWN_STATUS


def version_of(spec: ProviderSpec, text: str) -> str | None:
    """The version a CLI's ``--version`` printed, or ``None`` when the text is not that form."""
    match = re.fullmatch(spec.version_regex, strip_terminal(text).strip())
    return None if match is None else match[1]


def version_reason(spec: ProviderSpec, text: str) -> BrainReason | None:
    """``None`` for the pinned version, VERSION_MISMATCH for another, CLI_ERROR for no version."""
    version = version_of(spec, text)
    if version is None:
        return BrainReason.CLI_ERROR
    return None if version == spec.version_pin else BrainReason.VERSION_MISMATCH


def _anchored_lines(text: str) -> list[str]:
    return [_ERROR_PREFIX.sub("", line.strip()) for line in strip_terminal(text).splitlines()]


def live_stop_reason(spec: ProviderSpec, stderr_text: str) -> BrainReason | None:
    """NOT_SIGNED_IN as soon as the CLI's standard error shows its sign-in prompt during a call.

    O2 agy s10: a signed-out agy prints the prompt and then waits for its own timeout; the runner
    reads standard error as it arrives and stops the call at once (task B6).
    """
    for line in _anchored_lines(stderr_text):
        if any(re.match(pattern, line) for pattern in spec.sign_in_prompts):
            return BrainReason.NOT_SIGNED_IN
    return None


# --- classification -------------------------------------------------------------------------------


class RunnerStop(StrEnum):
    """Why the RUNNER ended a call itself; only the runner knows, so it tells ``classify``."""

    TIMEOUT = "TIMEOUT"
    """The outer deadline passed (SIGTERM to the group, SIGKILL 5 s later)."""
    CANCELLED = "CANCELLED"
    """Core sent ``call.cancel``."""
    RSS_LIMIT = "RSS_LIMIT"
    """The process group went over the memory cap."""
    OUTPUT_LIMIT = "OUTPUT_LIMIT"
    """Standard output or standard error went over its cap."""
    SIGN_IN_PROMPT = "SIGN_IN_PROMPT"
    """``live_stop_reason`` saw the sign-in prompt."""
    SPAWN_ERROR = "SPAWN_ERROR"
    """The process could not be started at all."""


_DECISIVE_STOPS: Final[Mapping[RunnerStop, BrainReason]] = MappingProxyType(
    {
        RunnerStop.CANCELLED: BrainReason.CANCELLED,
        RunnerStop.RSS_LIMIT: BrainReason.RESOURCE_LIMIT,
        RunnerStop.OUTPUT_LIMIT: BrainReason.OUTPUT_TOO_LARGE,
        RunnerStop.SPAWN_ERROR: BrainReason.SPAWN_FAILED,
    }
)
_LATE_STOPS: Final[Mapping[RunnerStop, BrainReason]] = MappingProxyType(
    {
        RunnerStop.TIMEOUT: BrainReason.TIMEOUT,
        RunnerStop.SIGN_IN_PROMPT: BrainReason.NOT_SIGNED_IN,
    }
)


class Classification(NamedTuple):
    """How a call ended: ``reason`` ``None`` is an answer to check (OK); otherwise ABSTAIN."""

    reason: BrainReason | None
    quota_until_utc_ns: int | None
    detail_code: str | None


_ANSWERED: Final = Classification(None, None, None)


def _abstain(reason: BrainReason, *detail: str) -> Classification:
    return Classification(reason, None, code_of(*detail))


def _utc_ns(moment: datetime) -> int:
    return (moment - _EPOCH) // _ONE_MICROSECOND * _NS_PER_MICROSECOND


def _within_horizon(moment: datetime, now_utc: datetime) -> bool:
    return now_utc < moment <= now_utc + MAX_RESET_HORIZON


def _identity_fault(spec: ProviderSpec, parse: StreamParse) -> Classification | None:
    """Who answered: an API key, a signed-out account or another CLI version is never an answer."""
    if parse.api_key_source is not None and parse.api_key_source != _NO_KEY_SOURCE:
        return _abstain(BrainReason.AUTH_METHOD_REFUSED, "api_key_source", parse.api_key_source)
    if parse.auth_error == _AUTHENTICATION_FAILED:
        return _abstain(BrainReason.NOT_SIGNED_IN, _AUTHENTICATION_FAILED)
    if parse.cli_version is not None and parse.cli_version != spec.version_pin:
        return _abstain(BrainReason.VERSION_MISMATCH, "version", parse.cli_version)
    return None


def _answered(spec: ProviderSpec, parse: StreamParse) -> bool:
    return (
        parse.fault is None
        and parse.finals == 1
        and parse.final_ok
        and parse.structured_output_json is not None
        and (parse.init_seen or not spec.lockdown_init_required)
    )


def _structured_failure(parse: StreamParse, now_utc: datetime) -> Classification | None:
    """The provider said why in a field: a rejected rate limit, or HTTP 529 (overloaded)."""
    if parse.rate_limit_status == _RATE_LIMIT_REJECTED:
        until = None
        resets_s = parse.rate_limit_resets_at_s
        now_s = _utc_ns(now_utc) // NS_PER_SECOND
        if resets_s is not None and now_s < resets_s <= now_s + _HORIZON_S:
            until = resets_s * NS_PER_SECOND
        return Classification(BrainReason.QUOTA_EXHAUSTED, until, "rate_limit:rejected")
    if _OVERLOADED_STATUS in parse.api_error_statuses:
        return _abstain(BrainReason.OVERLOADED, "api_status", str(_OVERLOADED_STATUS))
    return None


def _match_row(spec: ProviderSpec, line: str) -> tuple[int, ErrorText] | None:
    for index, row in enumerate(spec.error_texts):
        if re.match(row.pattern, line):
            return index, row
    return None


def _anchored(
    spec: ProviderSpec, texts: Sequence[str | None], now_utc: datetime
) -> Classification | None:
    """The first line of the failure text, standard error, then standard output, that starts
    with a text of the provider's table."""
    for text in texts:
        for line in _anchored_lines(text or ""):
            found = _match_row(spec, line)
            if found is None:
                continue
            index, row = found
            until = None
            if row.resets:
                moment = parse_reset(line, now_utc)
                until = None if moment is None else _utc_ns(moment)
            return Classification(row.reason, until, code_of(f"{spec.provider.value}.text{index}"))
    return None


def _output_fault(parse: StreamParse) -> Classification | None:
    """Output that holds more than one answer, or too much."""
    if parse.fault is ParseFault.TWO_FINALS:
        return _abstain(BrainReason.AMBIGUOUS_OUTPUT, "two_finals")
    if parse.fault is ParseFault.TOO_LARGE:
        return _abstain(BrainReason.OUTPUT_TOO_LARGE, "stdout")
    if parse.structured_fault == _TOO_LARGE:
        return _abstain(BrainReason.OUTPUT_TOO_LARGE, "answer")
    return None


def _final_fault(
    parse: StreamParse, exit_code: int | None, signal: int | None
) -> Classification | None:
    """The one final event names the failure, or carries an answer that cannot count."""
    if parse.fault is not None or parse.finals != 1:
        return None
    if parse.final_subtype == _MAX_TURNS_SUBTYPE:
        return _abstain(BrainReason.INVALID_OUTPUT, _MAX_TURNS_SUBTYPE)
    if not parse.final_ok:
        return None
    exited_ok = exit_code == 0 and signal is None
    if parse.structured_output_json is not None:
        return _abstain(BrainReason.CLI_ERROR, "exit_with_answer" if not exited_ok else "no_init")
    if not exited_ok:
        return None
    return _abstain(BrainReason.INVALID_OUTPUT, parse.structured_fault or "no_structured_output")


def _exit_reason(exit_code: int, parse: StreamParse) -> BrainReason:
    if exit_code in _TIMEOUT_EXITS and parse.finals == 0:
        return BrainReason.TIMEOUT
    if exit_code in _SPAWN_EXITS:
        return BrainReason.SPAWN_FAILED
    return BrainReason.CLI_ERROR


def _zero_exit_detail(parse: StreamParse) -> str:
    """Exit 0 without an answer: what the output looked like."""
    if parse.fault is ParseFault.EMPTY:
        return "empty_stdout"
    if parse.fault is not None:
        return code_of("stdout", parse.fault.value)
    return "failure_result" if parse.finals else "no_answer"


def _process_end(exit_code: int | None, signal: int | None, parse: StreamParse) -> Classification:
    """The exit code or signal, when nothing said more."""
    if signal is not None:
        reason = BrainReason.TIMEOUT if signal in _KILL_SIGNALS else BrainReason.CLI_ERROR
        return _abstain(reason, "signal", str(signal))
    if exit_code is None:
        return _abstain(BrainReason.CLI_ERROR, "no_exit_status")
    if exit_code != 0:
        return _abstain(_exit_reason(exit_code, parse), "exit", str(exit_code))
    return _abstain(BrainReason.CLI_ERROR, _zero_exit_detail(parse))


def _check_now(now_utc: datetime) -> None:
    if now_utc.tzinfo is None or now_utc.utcoffset() != timedelta(0):
        raise ValueError("now_utc must be an aware datetime in UTC")


def classify(  # noqa: PLR0913 - the plan's six inputs plus the clock reading and the runner's stop
    provider: ProviderId,
    exit_code: int | None,
    signal: int | None,
    stdout_tail: str,
    stderr_tail: str,
    parse: StreamParse,
    *,
    now_utc: datetime,
    stop: RunnerStop | None = None,
) -> Classification:
    """How one finished call ended (brain plan B5, "evidence order").

    1. A lockdown breach (``lockdown_fault``): LOCKDOWN_VIOLATION, whatever else happened; an init
       event that does not report its tools and MCP servers as lists is one (unproven).
    2. The runner's own stop: CANCELLED, RESOURCE_LIMIT, OUTPUT_TOO_LARGE, SPAWN_FAILED.
    3. Who answered: an API key source, an authentication error, another CLI version.
    4. An answer: exit 0, no signal, no stop, one successful final event (``is_error`` false)
       with an object ``structured_output`` (and the init event where the CLI has one). Then
       ``reason`` is ``None``.
    5. Structured failure fields: a rejected ``rate_limit_event`` (QUOTA until its reset), HTTP
       529 (OVERLOADED).
    6. The anchored table, over the failure text, then ``stderr_tail``, then ``stdout_tail``.
    7. The runner's deadline stop (TIMEOUT) or its sign-in stop (NOT_SIGNED_IN).
    8. The answer's own faults: two final events (AMBIGUOUS), a too large output, an unsatisfied
       schema (``error_max_turns``) or a success without ``structured_output`` (INVALID), an
       answer with a failing exit (CLI_ERROR, never OK: mutation M01).
    9. The process end: a kill signal or exit 124/137/143 without a final event is TIMEOUT, exit
       126/127 is SPAWN_FAILED, everything else CLI_ERROR (an exit 0 that carries a failure or
       nothing at all included).

    Raises:
        ValueError: the provider has no spec, ``parse`` belongs to another provider, both an exit
            code and a signal are given, or ``now_utc`` is not an aware UTC datetime.
    """
    spec = spec_of(provider)
    if parse.provider is not provider:
        raise ValueError("the parse belongs to another provider")
    if exit_code is not None and signal is not None:
        raise ValueError("a process ends with an exit code or by a signal, not both")
    _check_now(now_utc)
    breach = lockdown_fault(spec, parse)
    if breach is not None:
        return Classification(BrainReason.LOCKDOWN_VIOLATION, None, breach)
    if stop is not None and stop in _DECISIVE_STOPS:
        return _abstain(_DECISIVE_STOPS[stop], "runner", stop.value)
    identity = _identity_fault(spec, parse)
    if identity is not None:
        return identity
    if stop is None and exit_code == 0 and signal is None and _answered(spec, parse):
        return _ANSWERED
    texts = (parse.failure_text, stderr_tail, stdout_tail)
    steps: tuple[Callable[[], Classification | None], ...] = (
        lambda: _structured_failure(parse, now_utc),
        lambda: _anchored(spec, texts, now_utc),
        lambda: None if stop is None else _abstain(_LATE_STOPS[stop], "runner", stop.value),
        lambda: _output_fault(parse),
        lambda: _final_fault(parse, exit_code, signal),
    )
    for step in steps:
        found = step()
        if found is not None:
            return found
    return _process_end(exit_code, signal, parse)


# --- reset times ----------------------------------------------------------------------------------


def quota_backoff_s(unknown_resets: int) -> int:
    """Seconds to wait after the ``unknown_resets``-th QUOTA in a row (counted from 0) without a
    readable reset: 30 minutes, doubling, at most 6 hours (brain plan B5).

    Raises:
        ValueError: ``unknown_resets`` is negative.
    """
    if unknown_resets < 0:
        raise ValueError("unknown_resets must not be negative")
    if unknown_resets >= QUOTA_BACKOFF_MAX_S.bit_length():
        return QUOTA_BACKOFF_MAX_S
    return min(QUOTA_BACKOFF_FIRST_S << unknown_resets, QUOTA_BACKOFF_MAX_S)


def _in_delta(when: str, now_utc: datetime) -> datetime | None:
    match = _IN_DELTA.fullmatch(when)
    if match is None or (match["h"] is None and match["m"] is None):
        return None
    return now_utc + timedelta(hours=int(match["h"] or 0), minutes=int(match["m"] or 0))


def _hour_minute(match: re.Match[str]) -> tuple[int, int] | None:
    hour = int(match["hh"])
    minute = int(match["mm"] or 0)
    if minute > _LAST_MINUTE:
        return None
    ampm = match["ampm"]
    if ampm:
        if not 1 <= hour <= _AM_PM_HOURS:
            return None
        hour = hour % _AM_PM_HOURS + (_AM_PM_HOURS if ampm.lower().startswith("p") else 0)
    elif match["mm"] is None or hour > _LAST_HOUR:
        return None
    return hour, minute


def _utc_zone(match: re.Match[str]) -> bool:
    zone = match["tz"] or match["tz2"]
    return zone is None or zone.strip().lower() in _UTC_NAMES


def _on_date(match: re.Match[str], clock: tuple[int, int], now_utc: datetime) -> datetime | None:
    month = _MONTHS.index(match["mon"][:3].lower()) + 1
    weekday = match["wd"]
    for year in (now_utc.year, now_utc.year + 1):
        try:
            moment = datetime(year, month, int(match["day"]), *clock, tzinfo=UTC)
        except ValueError:
            return None
        if moment > now_utc:
            if weekday and _WEEKDAYS.index(weekday[:3].lower()) != moment.weekday():
                return None
            return moment
    return None


def _next_clock(match: re.Match[str], clock: tuple[int, int], now_utc: datetime) -> datetime:
    moment = now_utc.replace(hour=clock[0], minute=clock[1], second=0, microsecond=0)
    weekday = match["wd"]
    step = timedelta(days=1)
    if weekday:
        ahead = (_WEEKDAYS.index(weekday[:3].lower()) - now_utc.weekday()) % _DAYS_PER_WEEK
        moment += timedelta(days=ahead)
        step = timedelta(days=_DAYS_PER_WEEK)
    return moment if moment > now_utc else moment + step


def _moment_of(when: str, now_utc: datetime) -> datetime | None:
    moment = _in_delta(when, now_utc)
    if moment is not None:
        return moment
    match = _CLOCK_TIME.fullmatch(when)
    clock = None if match is None else _hour_minute(match)
    if match is None or clock is None or not _utc_zone(match):
        return None
    if match["mon"]:
        return _on_date(match, clock, now_utc)
    return _next_clock(match, clock, now_utc)


def parse_reset(text: str, now_utc: datetime) -> datetime | None:
    """When a usage limit ends, read from "resets <when>" in ``text``, in UTC.

    The child runs with TZ=UTC, so a bare clock time is UTC: "resets 3:45pm" is the next 15:45
    UTC after ``now_utc``, "resets Mon 12:00am" the next Monday 00:00 (across midnight when it is
    Sunday night), "resets Oct 20, 3pm" that day, "resets in 2h 30m" that much later. A time zone
    in parentheses other than UTC, an ambiguous bare number, an impossible time, or a moment more
    than ``MAX_RESET_HORIZON`` ahead gives ``None``: the caller then backs off
    (``quota_backoff_s``).

    Raises:
        ValueError: ``now_utc`` is not an aware UTC datetime.
    """
    _check_now(now_utc)
    clause = _RESET_CLAUSE.search(text)
    if clause is None:
        return None
    when = " ".join(clause["when"].split()).rstrip(".,;!")
    try:
        moment = _moment_of(when, now_utc)
        accepted = moment is not None and _within_horizon(moment, now_utc)
    except OverflowError:
        return None
    return moment if accepted else None


# --- terminal text and sign-in screens ------------------------------------------------------------


def _terminal_piece(match: re.Match[str]) -> str:
    osc = match["osc"]
    if osc is not None and osc.startswith(_OSC_LINK):
        fields = osc.split(";", _OSC_LINK_FIELDS - 1)
        target = fields[-1] if len(fields) == _OSC_LINK_FIELDS else ""
        return f"{target} " if target else ""
    return ""


def strip_terminal(text: str) -> str:
    """``text`` without terminal escapes: CSI, OSC, DCS/SOS/PM/APC strings, charset and other ESC
    sequences and control characters are removed; the target of an OSC-8 hyperlink is kept
    (followed by a space) so that the URL a link really opens can be checked; ``\\r\\n`` and a
    lone ``\\r`` become ``\\n``; tabs and newlines stay."""
    plain = _TERMINAL.sub(_terminal_piece, text)
    plain = plain.replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL.sub("", plain)


class UrlRefusal(StrEnum):
    """Why a URL on a sign-in screen was refused (the runner then refuses the sign-in)."""

    SCHEME = "SCHEME"
    USERINFO = "USERINFO"
    PORT = "PORT"
    HOST = "HOST"
    MALFORMED = "MALFORMED"


def check_login_url(url: str, hosts: frozenset[str]) -> UrlRefusal | None:
    """``None`` if ``url`` is an https URL whose host is exactly one of ``hosts``.

    Refused: another scheme (``http``, ``javascript:``, ``data:``), a user part
    (``https://claude.ai@evil.example/``), a port other than 443, a host that is not in the set
    (a look-alike or a sub-domain included), and anything malformed (white space, a backslash,
    text that is not ASCII, longer than ``MAX_URL_CHARS``). Core checks the same again before
    the portal shows a URL (task B7).
    """
    if len(url) > MAX_URL_CHARS or not url.isascii() or "\\" in url or any(map(str.isspace, url)):
        return UrlRefusal.MALFORMED
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return UrlRefusal.MALFORMED
    checks = (
        (parts.scheme.lower() != _HTTPS, UrlRefusal.SCHEME),
        ("@" in parts.netloc, UrlRefusal.USERINFO),
        (port is not None and port != _HTTPS_PORT, UrlRefusal.PORT),
        (not parts.hostname, UrlRefusal.MALFORMED),
        (parts.hostname not in hosts, UrlRefusal.HOST),
    )
    return next((refusal for failed, refusal in checks if failed), None)


@dataclass(frozen=True, slots=True)
class LoginView:
    """What a sign-in screen shows, as the runner may act on it (never the raw text).

    ``url`` is set only when every URL on the screen passed ``check_login_url``; otherwise
    ``refusal`` names the first failure and ``refused_host`` its host (or ``None``).
    """

    url: str | None
    refusal: UrlRefusal | None
    refused_host: str | None
    device_code: str | None
    paste_prompt: bool
    password_prompt: bool
    token_shaped: bool
    success: bool


def _token_shaped(text: str) -> bool:
    if _TOKEN_PREFIXED.search(text):
        return True
    return any(
        _DIGIT.search(run) and _LOWER.search(run) and _UPPER.search(run)
        for run in _LONG_RUN.findall(text)
    )


def _host_of(url: str) -> str | None:
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return None
    return None if host is None else code_of(host)


def _starts_line(patterns: Iterable[str], lines: Sequence[str]) -> bool:
    return any(re.match(pattern, line) for pattern in patterns for line in lines)


def extract_login(text: str, spec: ProviderSpec) -> LoginView:
    """Read a sign-in screen (the PTY text of the CLI's official sign-in, task B6).

    The text is first cleaned by ``strip_terminal``. Every URL-like token (any ``scheme://`` and
    ``javascript:``, ``vbscript:``, ``data:``) must pass ``check_login_url`` with the spec's hosts;
    the first one that does not refuses the screen. A password or passphrase prompt (English or
    Arabic) and token-shaped text (``sk-``, ``eyJ``, ``gh[opsu]_`` and similar prefixes, or a run
    of 40 or more base64 characters mixing digits, lower and upper case) are reported; the URLs
    themselves are left out of the token check (their state and challenge values look like
    tokens by design).
    """
    clean = strip_terminal(text)
    urls = [token.rstrip(_URL_TRAILING) for token in _URL_CANDIDATE.findall(clean)]
    refusal: UrlRefusal | None = None
    refused_host: str | None = None
    for url in urls:
        refusal = check_login_url(url, spec.login_url_hosts)
        if refusal is not None:
            refused_host = _host_of(url)
            break
    rest = _URL_CANDIDATE.sub(" ", clean)
    lines = [line.strip() for line in clean.splitlines()]
    device_code = None
    if spec.login_kind is LoginKind.DEVICE_CODE:
        found = re.search(spec.code_regex, rest)
        device_code = None if found is None else found[0]
    success = () if spec.success_detector is None else (spec.success_detector,)
    return LoginView(
        url=urls[0] if urls and refusal is None else None,
        refusal=refusal,
        refused_host=refused_host,
        device_code=device_code,
        paste_prompt=_starts_line(spec.paste_prompts, lines),
        password_prompt=_PASSWORD_PROMPT.search(clean) is not None,
        token_shaped=_token_shaped(rest),
        success=_starts_line(success, lines),
    )


def classify_attestd_tool_fault(
    provider: ProviderId, fault_code: str, *, now_utc: datetime
) -> Classification:
    """Normalize a deny-only local IPC fault after the caller authenticated it.

    This pure L0 function authenticates no socket and invents no vendor tool name,
    version, answer or execution time. The fixed marker is internal provenance;
    the existing classifier's lockdown priority owns the resulting reason.
    """
    if (
        type(provider) is not ProviderId
        or provider is not ProviderId.GROK_CLI
        or type(fault_code) is not str
        or fault_code != "TOOL_EVENT"
    ):
        raise ValueError("unsupported attestd tool fault")
    reading = _Reading(provider)
    reading.tool_uses.append("attestd_tool_event")
    return classify(provider, None, None, "", "", reading.frozen(), now_utc=now_utc)
