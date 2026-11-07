"""attestd's minimal answer extractor for the attested kinds (P78-2 D3, R8).

Owner documents: .cache/si-design/PLAN.md 4.7 (attestd computes answer_sha256 over the exact
bytes it read) and the P78-2 runtime design (D3). Classification stays in the L0
``trader_domain.brain_cli`` that the runner runs over the sealed memfd. attestd only needs the
ONE answer it attests, so this module is a pinned stdlib copy of the narrow path by which the L0
parser accepts an answer, and nothing else:

* claude_cli (stream-json): every non-empty line one strict JSON object with a text ``type``;
  an init event reporting ``tools`` and ``mcp_servers`` as lists, every tool and every tool use
  ``StructuredOutput``, no MCP server, no API-key source, no authentication error, the pinned
  CLI version; exactly one ``result`` event with ``subtype`` success and ``is_error`` false;
  the answer is its ``structured_output`` object;
* agy_cli (one JSON envelope): ``status`` SUCCESS; the answer is ``structured_output``; the
  ``response`` text is never read (brain plan B5, mutation M04);
* codex_cli (exec --json lines): only agent_message, reasoning and error items (any other item
  is a lockdown breach); exactly one final event, ``turn.completed``; the answer is the last
  completed agent_message text, which must be one strict JSON object.

The process must have exited 0 with no attestd stop. The answer bytes are the compact ASCII JSON
the L0 parser produces (key order and number text kept), at most 64 KiB. Anything else, any
other provider included, yields no answer, so nothing is attested. Parity with the L0 parser
is tested on the S01-S26 corpus and on refusal cells (tests/safebox/attestd/test_answer.py).
One pinned divergence, in the safe direction only: the L0 reader keeps the LAST init event's
API-key source and CLI version and the LAST assistant error, while this copy refuses as soon as
ANY of them is wrong, so attestd may decline to attest an answer, never attest a refused one.

``claude_lockdown_breach`` gives the lockdown part of the claude path, line by line, to the R8
live watch (``live_watch.py``), so the live stop and this extractor share one definition.
"""

import json
import re
from collections.abc import Callable, Iterable, Mapping
from decimal import Decimal
from itertools import accumulate
from typing import Final, cast

from trader_safebox.attestd.reply import OutputStop

MAX_ANSWER_BYTES: Final = 64 * 1024
MAX_STDOUT_CHARS: Final = 4 * 1024 * 1024
MAX_NESTING: Final = 32
_MAX_NAME_CHARS: Final = 64
_CLAUDE_TOOLS: Final = frozenset({"StructuredOutput"})
_CODEX_ITEMS: Final = frozenset({"agent_message", "reasoning", "error"})
_CODEX_ITEM_EVENTS: Final = frozenset({"item.started", "item.updated", "item.completed"})
_CODEX_FINALS: Final = frozenset({"turn.completed", "turn.failed"})
_NO_KEY_SOURCE: Final = "none"
_AUTHENTICATION_FAILED: Final = "authentication_failed"
_JSON_STRING: Final = re.compile(r'"(?:[^"\\]++|\\.)*+"', re.DOTALL)
_NOT_A_BRACKET: Final = re.compile(r"[^\[\]{}]")
_OSC: Final = r"(?:\x1b\]|\x9d)(?P<osc>[^\x07\x1b\x9c]*)(?:\x07|\x1b\\|\x9c)"
_STRING_SEQUENCE: Final = r"(?:\x1b[PX^_]|[\x90\x98\x9e\x9f])[^\x1b\x9c]*(?:\x1b\\|\x9c)"
_CSI: Final = r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]"
_CHARSET: Final = r"\x1b[()*+\-./][ -~]"
_OTHER_ESCAPE: Final = r"\x1b[ -/]*[0-~]"
_TERMINAL: Final = re.compile(f"{_OSC}|{_STRING_SEQUENCE}|{_CSI}|{_CHARSET}|{_OTHER_ESCAPE}")
_CONTROL: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_OSC_LINK: Final = "8;"
_OSC_LINK_FIELDS: Final = 3


class _RefusedError(ValueError):
    """No answer: the output left the one accepted path (never echoes output)."""


def _refuse_constant(_text: str) -> object:
    raise _RefusedError


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _RefusedError
    return result


def _nesting(text: str) -> int:
    brackets = _NOT_A_BRACKET.sub("", _JSON_STRING.sub("", text))
    return max(accumulate(1 if char in "[{" else -1 for char in brackets), default=0)


def _first_object(text: str) -> tuple[dict[str, object], str]:
    if _nesting(text) > MAX_NESTING:
        raise _RefusedError
    decoder = json.JSONDecoder(
        parse_float=Decimal, parse_constant=_refuse_constant, object_pairs_hook=_unique
    )
    try:
        value, end = decoder.raw_decode(text)
    except (ValueError, RecursionError):
        raise _RefusedError from None
    if not isinstance(value, dict):
        raise _RefusedError
    return value, text[end:]


def _strict_object(text: str) -> dict[str, object]:
    value, rest = _first_object(text.strip())
    if rest.strip():
        raise _RefusedError
    return value


def _json_text(value: object) -> str:
    """Compact ASCII JSON, key order and number text kept (the L0 ``_json_text``)."""
    if isinstance(value, dict):
        items = (f"{json.dumps(key)}:{_json_text(item)}" for key, item in value.items())
        return "{" + ",".join(items) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_json_text(item) for item in value) + "]"
    if isinstance(value, bool | str) or value is None:
        return json.dumps(value, ensure_ascii=True)
    if isinstance(value, int | Decimal):
        return str(value)
    raise _RefusedError


def _answer_object(value: object) -> str:
    if not isinstance(value, dict):
        raise _RefusedError
    text = _json_text(value)
    if len(text) > MAX_ANSWER_BYTES:
        raise _RefusedError
    return text


def _name(value: object) -> str:
    return value[:_MAX_NAME_CHARS] if isinstance(value, str) and value else "?"


def _text(obj: Mapping[str, object], key: str) -> str | None:
    value = obj.get(key)
    return value if isinstance(value, str) else None


def _terminal_piece(match: re.Match[str]) -> str:
    osc = match["osc"]
    if osc is not None and osc.startswith(_OSC_LINK):
        fields = osc.split(";", _OSC_LINK_FIELDS - 1)
        target = fields[-1] if len(fields) == _OSC_LINK_FIELDS else ""
        return f"{target} " if target else ""
    return ""


def strip_terminal(text: str) -> str:
    """``text`` without terminal escapes, as L0 ``brain_cli.strip_terminal`` (live_watch too)."""
    plain = _TERMINAL.sub(_terminal_piece, text)
    plain = plain.replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL.sub("", plain)


def _events(lines: Iterable[str]) -> Iterable[dict[str, object]]:
    """Strict JSON events of a line stream, refusing as the L0 reader does on its first fault."""
    size = 0
    seen = False
    for raw in lines:
        size += len(raw) + 1
        if size > MAX_STDOUT_CHARS:
            raise _RefusedError
        line = raw.strip()
        if not line:
            continue
        seen = True
        event = _strict_object(line)
        if not isinstance(event.get("type"), str):
            raise _RefusedError
        yield event
    if not seen:
        raise _RefusedError


def _init_breach(event: Mapping[str, object]) -> bool:
    """The init event does not prove the lockdown (L0 ``_on_init`` read by ``lockdown_fault``)."""
    tools = event.get("tools")
    servers = event.get("mcp_servers")
    if not isinstance(tools, list) or not isinstance(servers, list) or servers:
        return True
    return any(_name(tool) not in _CLAUDE_TOOLS for tool in tools)


def _foreign_tool_use(event: Mapping[str, object]) -> bool:
    """An assistant event uses a tool other than StructuredOutput (L0 ``_on_assistant``)."""
    message = event.get("message")
    blocks = message.get("content") if isinstance(message, dict) else None
    for block in blocks if isinstance(blocks, list) else []:
        used = isinstance(block, dict) and (_text(block, "type") or "").endswith("tool_use")
        if used and _name(cast("dict[str, object]", block).get("name")) not in _CLAUDE_TOOLS:
            return True
    return False


def claude_lockdown_breach(line: str) -> bool:
    """One claude stream-json line breaches the lockdown (the P78-2 R8 live watch, M23).

    The line is read as the L0 reader reads it (stripped, one strict JSON object with a text
    ``type``). An init event that does not report ``tools`` and ``mcp_servers`` as lists, or
    lists a tool other than StructuredOutput or any MCP server, and an assistant event that uses
    a tool other than StructuredOutput, are breaches (L0 ``lockdown_fault``). A line the L0 reader
    refuses is no breach here: the live watch only ends a call sooner, the L0 reason stands.
    """
    text = line.strip()
    if not text:
        return False
    try:
        event = _strict_object(text)
    except _RefusedError:
        return False
    kind = event.get("type")
    if kind == "system" and _text(event, "subtype") == "init":
        return _init_breach(event)
    return kind == "assistant" and _foreign_tool_use(event)


def _claude_init(event: Mapping[str, object], version: str) -> None:
    if _init_breach(event):
        raise _RefusedError
    source = _text(event, "apiKeySource")
    reported = _text(event, "claude_code_version")
    if (source is not None and source != _NO_KEY_SOURCE) or (
        reported is not None and reported != version
    ):
        raise _RefusedError


def _claude_assistant(event: Mapping[str, object]) -> None:
    error = _text(event, "error")
    if error and _name(error) == _AUTHENTICATION_FAILED:
        raise _RefusedError
    if _foreign_tool_use(event):
        raise _RefusedError


def _claude(text: str, version: str) -> str:
    init_seen = False
    answer: str | None = None
    finals = 0
    for event in _events(text.splitlines()):
        kind = event["type"]
        if kind == "system" and _text(event, "subtype") == "init":
            init_seen = True
            _claude_init(event, version)
        elif kind == "assistant":
            _claude_assistant(event)
        elif kind == "result":
            finals += 1
            if finals > 1:
                raise _RefusedError
            if event.get("is_error") is not False or _text(event, "subtype") != "success":
                raise _RefusedError
            answer = _answer_object(event.get("structured_output"))
    if not init_seen or finals != 1 or answer is None:
        raise _RefusedError
    return answer


def _agy(text: str, _version: str) -> str:
    body = text.strip()
    if not body or len(text) > MAX_STDOUT_CHARS:
        raise _RefusedError
    envelope, rest = _first_object(body)
    if rest.strip() or _text(envelope, "status") != "SUCCESS":
        raise _RefusedError
    return _answer_object(envelope.get("structured_output"))


def _codex(text: str, _version: str) -> str:
    candidate: str | None = None
    finals = 0
    for event in _events(text.splitlines()):
        kind = event["type"]
        if kind in _CODEX_ITEM_EVENTS:
            item = event.get("item")
            # A missing or unknown item type is a lockdown breach in the L0 reader as well.
            if not isinstance(item, dict) or _text(item, "type") not in _CODEX_ITEMS:
                raise _RefusedError
            if kind == "item.completed" and _text(item, "type") == "agent_message":
                found = _text(item, "text")
                candidate = found if found is not None else candidate
        elif kind in _CODEX_FINALS:
            finals += 1
            if finals > 1 or kind != "turn.completed":
                raise _RefusedError
    if finals != 1 or candidate is None:
        raise _RefusedError
    return _answer_object(_strict_object(strip_terminal(candidate)))


_EXTRACTORS: Final[Mapping[str, Callable[[str, str], str]]] = {
    "claude_cli": _claude,
    "agy_cli": _agy,
    "codex_cli": _codex,
}


def extract_answer(
    provider: str,
    stdout: bytes,
    *,
    version: str,
    exit_code: int | None,
    signal: int | None,
    stop: OutputStop | None,
) -> bytes | None:
    """The compact answer bytes attestd may attest for one finished call, or ``None``."""
    extractor = _EXTRACTORS.get(provider) if type(provider) is str else None
    if (
        extractor is None
        or type(stdout) is not bytes
        or type(version) is not str
        or stop is not None
        or signal is not None
        or exit_code != 0
        or type(exit_code) is not int
    ):
        return None
    try:
        text = stdout.decode("utf-8")
        return extractor(text, version).encode("ascii")
    except (_RefusedError, UnicodeError):
        return None
