"""The closed e-mail templates of the safe box and their renderer (si-design 4.17, ATK-14).

Owner document: .cache/si-design/PLAN.md section 4.17 ("Closed templates": a CLOSED schema per
    template_id in mail/data/templates.toml; enums, Decimal strings, ids and symbols by regex, UTC
    timestamps, at most one AI_TEXT field, only on the CORE promotion mail and the weekly report,
    always through the sanitizer; the subject, every link and every fixed line are constants and
    the urgency comes from the template; any other field or a field that fails its type refuses
    the whole mail, MAIL.SCHEMA, a SECURITY_EVENT; the marker check on the whole rendered mail;
    links are fixed templates; the fixed footer), 4.4 (mail.send {template_id, fields} from core
    and sictl; the mail identity is DATA and a mail recipient field is LOCKED), 4.8 (approvals
    carry no code by e-mail, only the 8-hex fingerprint), task SI7 (tests: mail.send with the
    marker, a homoglyph or tatweel marker, a free-text value in a non-AI field, free text in a
    subject or a 844 link is refused; mail.send fields carrying an address or host are refused; a
    frozen test: no e-mail template contains a field from the pairing or approval tables) and P17
    FN12 (Arabic fixed templates, the include_amounts switch, never a secret, key id or untrusted
    text; retargeted into sbox by P17 AMENDMENT 3).
Filled in: the CACHE candidate SB-SI7-CACHE (2026-10-23). Not adopted.

The table is checked when it is loaded (``TemplateTableError``): every template has an origin
(CORE and SICTL templates are reachable through mail.send by that peer only; SBOX templates are
sbox's own mails, rendered by ``render_own``), an urgency, a subject that starts with the origin's
tag, lines, links that start with the origin's page (the portal for core and sictl, the safe-box
page for sbox) and a closed field set. Subject placeholders are ENUM fields only, link placeholders
ENUM or ID fields only; FINGERPRINT8 and the MASKED_KEY id are sbox-only; no field is named after
an address, a host, a template constant or a pairing or approval handle; every core and sictl
constant passes the marker and link checks and no core or sictl subject names the safe box.

``render_mail_send`` refuses with ``MailSchemaError`` (code MAIL.SCHEMA, a SECURITY_EVENT for the
caller to record): an unknown template, a template of another origin, a value of the wrong type,
a missing or extra field, a value outside its kind, and a rendered mail that carries the safe-box
marker or points at the safe-box page, checked on the whole mail both with the raw AI text and with
what the slot finally shows. Its result carries the closed core/sictl budget attempt
(core_budget.CoreMailAttempt) whose urgency and condition key come from the template.

Not here: SMTP, the queue, batching, reminders, the sbox reserve, the recipient (sbox.db
mail_identity) and the composer that puts his phrase in the first line and the footer at the end.
Pure apart from ``load_template_table`` (which reads the packaged data file); no clock, no network.
"""

import hashlib
import re
import tomllib
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Final

from trader_safebox.approve.fingerprints import APPROVAL_TABLE_FIELDS
from trader_safebox.mail.core_budget import CoreMailActor, CoreMailAttempt
from trader_safebox.mail.sanitize import (
    Refusal,
    has_safebox_link,
    has_safebox_marker,
    mentions_safebox,
    sanitize_ai_text,
)

TEMPLATES_PATH: Final = Path(__file__).resolve().parent / "data" / "templates.toml"
TABLE_FORMAT: Final = 1
BOT_SUBJECT_PREFIX: Final = "[البوت] "
SAFEBOX_SUBJECT_PREFIX: Final = "[الصندوق الآمن] "
PORTAL_LINK_PREFIX: Final = "https://172.31.0.2:8443/"
SAFEBOX_LINK_PREFIX: Final = "https://172.31.2.2:844/"
AI_TEXT_TEMPLATES: Final = frozenset({"SI_CORE_PROMOTION", "SI_WEEKLY_REPORT"})
NO_CONDITION_KEY: Final = "*"
MAX_CONSTANT_CHARS: Final = 400
MAX_LIST_ITEMS: Final = 64
MAX_SCALE: Final = 8

PAIRING_TABLE_FIELDS: Final = frozenset(
    {
        "display_id",
        "pair_id",
        "pre_pair_token",
        "pre_pair_token_sha256",
        "device_cookie",
        "cookie",
        "cookie_sha256",
        "csrf_token",
        "phrase",
    }
)
"""The pairing, device and phrase fields that act on or identify a pairing: no e-mail template may
carry one (ATK-13: nothing secret travels by e-mail). His phrase reaches a mail only as its first
line, put there by the composer, never as a template field."""

RESERVED_FIELD_NAMES: Final = frozenset(
    {
        "address",
        "recipient",
        "recipients",
        "to",
        "cc",
        "bcc",
        "from",
        "sender",
        "reply_to",
        "host",
        "smtp_host",
        "port",
        "smtp_port",
        "subject",
        "urgency",
        "template_id",
        "include_amounts",
        "condition_key",
        "link",
        "url",
        "footer",
    }
)
"""Names a field may never have: an address or host (CA-04; a recipient field is LOCKED) or a
template constant (the subject, the urgency, the links)."""

_FORBIDDEN_CONSTANT_CATEGORIES: Final = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})
_TEMPLATE_ID: Final = re.compile(r"[A-Z][A-Z0-9_]{2,47}")
_FIELD_NAME: Final = re.compile(r"[a-z][a-z0-9_]{0,31}")
_ENUM_KEY: Final = re.compile(r"[A-Z][A-Z0-9_]{0,31}")
_PLACEHOLDER: Final = re.compile(r"\{([a-z][a-z0-9_]{0,31})\}")
_URL_TAIL: Final = re.compile(r"[A-Za-z0-9/_-]*")
_DECIMAL: Final = re.compile(r"(-?)(0|[1-9][0-9]{0,17})(?:\.([0-9]{1,8}))?")
_COUNT: Final = re.compile(r"0|[1-9][0-9]{0,9}")
_UTC: Final = re.compile(
    r"(?P<year>[0-9]{4})-(?P<month>[0-9]{2})-(?P<day>[0-9]{2})"
    r"T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]Z"
)
_FINGERPRINT8: Final = re.compile(r"[0-9a-f]{8}")


class Origin(StrEnum):
    """Who may have a template rendered: core or sictl through mail.send, or sbox itself."""

    CORE = "CORE"
    SICTL = "SICTL"
    SBOX = "SBOX"


class Urgency(StrEnum):
    """A template constant; never chosen by the caller."""

    NORMAL = "NORMAL"
    URGENT = "URGENT"


class FieldKind(StrEnum):
    """The closed field kinds of 4.17."""

    ENUM = "ENUM"
    DECIMAL = "DECIMAL"
    COUNT = "COUNT"
    ID = "ID"
    UTC = "UTC"
    FINGERPRINT8 = "FINGERPRINT8"
    AI_TEXT = "AI_TEXT"


class IdKind(StrEnum):
    """The closed id shapes; the patterns live in code, so the data cannot widen them."""

    SYMBOL = "SYMBOL"
    RELEASE = "RELEASE"
    MASKED_KEY = "MASKED_KEY"
    CHAIN_HEAD = "CHAIN_HEAD"


ID_PATTERNS: Final[Mapping[IdKind, re.Pattern[str]]] = MappingProxyType(
    {
        IdKind.SYMBOL: re.compile(r"[A-Z0-9][A-Z0-9_-]{1,31}"),
        IdKind.RELEASE: re.compile(r"[0-9a-f]{12}"),
        IdKind.MASKED_KEY: re.compile(r"[A-Za-z0-9]{4}\*{4}[A-Za-z0-9]{4}"),
        IdKind.CHAIN_HEAD: re.compile(r"[0-9a-f]{64}"),
    }
)
_NEVER: Final = re.compile(r"(?!)")
_KIND_PATTERNS: Final[Mapping[FieldKind, re.Pattern[str]]] = MappingProxyType(
    {FieldKind.COUNT: _COUNT, FieldKind.FINGERPRINT8: _FINGERPRINT8}
)
SBOX_ONLY_FIELD_KINDS: Final = frozenset({FieldKind.FINGERPRINT8})
SBOX_ONLY_ID_KINDS: Final = frozenset({IdKind.MASKED_KEY})
CONDITION_FIELD_KINDS: Final = frozenset({FieldKind.ENUM, FieldKind.ID, FieldKind.FINGERPRINT8})
_FIELD_REQUIRED: Final[Mapping[FieldKind, frozenset[str]]] = MappingProxyType(
    {
        **{kind: frozenset({"kind"}) for kind in FieldKind},
        FieldKind.ENUM: frozenset({"kind", "values"}),
        FieldKind.ID: frozenset({"kind", "id"}),
    }
)
_DECIMAL_OPTIONS: Final = frozenset({"signed", "max_scale", "money"})


class MailSchemaReason(StrEnum):
    """Why mail.send (or sbox's own render) refused a whole mail."""

    UNKNOWN_TEMPLATE = "UNKNOWN_TEMPLATE"
    WRONG_ORIGIN = "WRONG_ORIGIN"
    BAD_TYPE = "BAD_TYPE"
    MISSING_FIELD = "MISSING_FIELD"
    EXTRA_FIELD = "EXTRA_FIELD"
    BAD_VALUE = "BAD_VALUE"
    MARKER = "MARKER"
    SAFEBOX_LINK = "SAFEBOX_LINK"


class MailSchemaError(ValueError):
    """MAIL.SCHEMA: the whole mail is refused. The message names the reason only, never a value;
    the caller records it as a SECURITY_EVENT (4.17)."""

    code: Final = "MAIL.SCHEMA"
    security_event: Final = True

    def __init__(self, reason: MailSchemaReason) -> None:
        super().__init__(f"MAIL.SCHEMA {reason.value}")
        self.reason = reason


class TemplateTableError(ValueError):
    """The template table itself breaks a rule (safe-box data; never a caller's input)."""


@dataclass(frozen=True, slots=True)
class Piece:
    """A run of constant text, or a placeholder when ``field`` is set."""

    literal: str
    field: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class FieldSpec:
    """One closed field of a template."""

    name: str
    kind: FieldKind
    values: Mapping[str, str]
    id_kind: IdKind | None
    signed: bool
    max_scale: int
    money: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkSpec:
    """A fixed link: a constant label and a URL on the origin's page."""

    label: str
    url: tuple[Piece, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplateSpec:
    """One closed template."""

    template_id: str
    origin: Origin
    urgency: Urgency
    subject: tuple[Piece, ...]
    lines: tuple[tuple[Piece, ...], ...]
    links: tuple[LinkSpec, ...]
    fields: Mapping[str, FieldSpec]
    condition: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplateTable:
    """The loaded table: the sha256 of its bytes, the fixed footer and the templates."""

    sha256: str
    footer: str
    templates: Mapping[str, TemplateSpec]


@dataclass(frozen=True, slots=True, kw_only=True)
class RenderedMail:
    """A rendered mail without his phrase line and the footer (the composer adds both)."""

    template_id: str
    origin: Origin
    urgency: Urgency
    subject: str
    lines: tuple[str, ...]
    links: tuple[tuple[str, str], ...]
    condition_key: str | None
    ai_text_refusal: Refusal | None


@dataclass(frozen=True, slots=True, kw_only=True)
class MailSend:
    """An accepted mail.send: the mail and the closed core/sictl budget attempt for it."""

    mail: RenderedMail
    attempt: CoreMailAttempt


_ORIGIN_OF_ACTOR: Final[Mapping[CoreMailActor, Origin]] = MappingProxyType(
    {CoreMailActor.CORE: Origin.CORE, CoreMailActor.SICTL: Origin.SICTL}
)


# --- loading the table ----------------------------------------------------------------------------


def _table(
    value: object, where: str, required: frozenset[str], optional: frozenset[str] = frozenset()
) -> dict[str, object]:
    if type(value) is not dict:
        raise TemplateTableError(f"{where}: not a table")
    keys = set(value)
    if not (required <= keys <= required | optional):
        raise TemplateTableError(f"{where}: keys {sorted(keys)} differ from the schema")
    return value


def _list(value: object, where: str) -> list[object]:
    if type(value) is not list or len(value) > MAX_LIST_ITEMS:
        raise TemplateTableError(f"{where}: not a list of at most {MAX_LIST_ITEMS}")
    return value


def _member[E: StrEnum](kind: type[E], value: object, where: str) -> E:
    if type(value) is not str or value not in {member.value for member in kind}:
        raise TemplateTableError(f"{where}: not a {kind.__name__}")
    return kind(value)


def _constant(value: object, where: str) -> str:
    if type(value) is not str or not value or len(value) > MAX_CONSTANT_CHARS:
        raise TemplateTableError(f"{where}: not a constant text of 1..{MAX_CONSTANT_CHARS}")
    if any(unicodedata.category(ch) in _FORBIDDEN_CONSTANT_CATEGORIES for ch in value):
        raise TemplateTableError(f"{where}: a control, format or separator character")
    return value


def _imitation_free(origin: Origin, text: str, where: str) -> None:
    if origin is not Origin.SBOX and (has_safebox_marker(text) or has_safebox_link(text)):
        raise TemplateTableError(f"{where}: a safe-box marker or link in a {origin} constant")


def _pieces(text: str, where: str) -> tuple[Piece, ...]:
    pieces: list[Piece] = []
    position = 0
    for match in (*_PLACEHOLDER.finditer(text), None):
        end = len(text) if match is None else match.start()
        literal = text[position:end]
        if "{" in literal or "}" in literal:
            raise TemplateTableError(f"{where}: a brace outside a placeholder")
        if literal:
            pieces.append(Piece(literal=literal, field=None))
        if match is not None:
            pieces.append(Piece(literal="", field=match.group(1)))
            position = match.end()
    return tuple(pieces)


def _flag(value: object, where: str) -> bool:
    if type(value) is not bool:
        raise TemplateTableError(f"{where}: not a boolean")
    return value


def _enum_values(origin: Origin, value: object, where: str) -> Mapping[str, str]:
    if type(value) is not dict or not 0 < len(value) <= MAX_LIST_ITEMS:
        raise TemplateTableError(f"{where}: values must hold 1..{MAX_LIST_ITEMS} entries")
    values: dict[str, str] = {}
    for key, display in value.items():
        if type(key) is not str or _ENUM_KEY.fullmatch(key) is None:
            raise TemplateTableError(f"{where}: enum key {key!r} is not allowed")
        values[key] = _constant(display, f"{where}.{key}")
        _imitation_free(origin, values[key], f"{where}.{key}")
    return MappingProxyType(values)


def _decimal_options(table: dict[str, object], where: str) -> tuple[bool, int, bool]:
    signed = _flag(table.get("signed", False), where)
    money = _flag(table.get("money", False), where)
    scale = table.get("max_scale", MAX_SCALE)
    if type(scale) is not int or not 0 <= scale <= MAX_SCALE:
        raise TemplateTableError(f"{where}: max_scale must be 0..{MAX_SCALE}")
    return signed, scale, money


def _field(origin: Origin, name: object, value: object, where: str) -> FieldSpec:
    if (
        type(name) is not str
        or _FIELD_NAME.fullmatch(name) is None
        or name in RESERVED_FIELD_NAMES
        or name in PAIRING_TABLE_FIELDS
        or name in APPROVAL_TABLE_FIELDS
    ):
        raise TemplateTableError(f"{where}: field name {name!r} is not allowed")
    where = f"{where}.{name}"
    if type(value) is not dict:
        raise TemplateTableError(f"{where}: not a table")
    kind = _member(FieldKind, value.get("kind"), where)
    optional = _DECIMAL_OPTIONS if kind is FieldKind.DECIMAL else frozenset()
    table = _table(value, where, _FIELD_REQUIRED[kind], optional)
    if kind in SBOX_ONLY_FIELD_KINDS and origin is not Origin.SBOX:
        raise TemplateTableError(f"{where}: {kind} only in sbox's own templates")
    id_kind = _member(IdKind, table["id"], where) if kind is FieldKind.ID else None
    if id_kind in SBOX_ONLY_ID_KINDS and origin is not Origin.SBOX:
        raise TemplateTableError(f"{where}: {id_kind} only in sbox's own templates")
    values = (
        _enum_values(origin, table["values"], where)
        if kind is FieldKind.ENUM
        else MappingProxyType({})
    )
    signed, scale, money = (
        _decimal_options(table, where) if kind is FieldKind.DECIMAL else (False, 0, False)
    )
    return FieldSpec(
        name=name,
        kind=kind,
        values=values,
        id_kind=id_kind,
        signed=signed,
        max_scale=scale,
        money=money,
    )


def _fields(origin: Origin, value: object, where: str) -> Mapping[str, FieldSpec]:
    if type(value) is not dict or len(value) > MAX_LIST_ITEMS:
        raise TemplateTableError(f"{where}.fields: not a table of at most {MAX_LIST_ITEMS}")
    return MappingProxyType(
        {name: _field(origin, name, spec, f"{where}.fields") for name, spec in value.items()}
    )


def _subject(origin: Origin, value: object, where: str) -> tuple[Piece, ...]:
    text = _constant(value, f"{where}.subject")
    prefix = SAFEBOX_SUBJECT_PREFIX if origin is Origin.SBOX else BOT_SUBJECT_PREFIX
    if not text.startswith(prefix):
        raise TemplateTableError(f"{where}.subject: must start with the {origin} tag")
    if origin is not Origin.SBOX and mentions_safebox(text.removeprefix(prefix)):
        raise TemplateTableError(f"{where}.subject: a {origin} subject names the safe box")
    _imitation_free(origin, text, f"{where}.subject")
    return _pieces(text, f"{where}.subject")


def _lines(origin: Origin, value: object, where: str) -> tuple[tuple[Piece, ...], ...]:
    raw = _list(value, f"{where}.lines")
    if not raw:
        raise TemplateTableError(f"{where}.lines: empty")
    lines: list[tuple[Piece, ...]] = []
    for index, line in enumerate(raw):
        text = _constant(line, f"{where}.lines[{index}]")
        _imitation_free(origin, text, f"{where}.lines[{index}]")
        lines.append(_pieces(text, f"{where}.lines[{index}]"))
    return tuple(lines)


def _link(origin: Origin, value: object, where: str) -> LinkSpec:
    table = _table(value, where, frozenset({"label", "url"}))
    label = _constant(table["label"], f"{where}.label")
    if "{" in label or "}" in label:
        raise TemplateTableError(f"{where}.label: a link label is a constant")
    _imitation_free(origin, label, f"{where}.label")
    url = _constant(table["url"], f"{where}.url")
    prefix = SAFEBOX_LINK_PREFIX if origin is Origin.SBOX else PORTAL_LINK_PREFIX
    if not url.startswith(prefix):
        raise TemplateTableError(f"{where}.url: a {origin} link must start with {prefix}")
    tail = _pieces(url.removeprefix(prefix), f"{where}.url")
    if any(piece.field is None and _URL_TAIL.fullmatch(piece.literal) is None for piece in tail):
        raise TemplateTableError(f"{where}.url: a character outside A-Z a-z 0-9 / _ -")
    _imitation_free(origin, url, f"{where}.url")
    return LinkSpec(label=label, url=(Piece(literal=prefix, field=None), *tail))


def _links(origin: Origin, value: object, where: str) -> tuple[LinkSpec, ...]:
    raw = _list(value, f"{where}.links")
    return tuple(_link(origin, link, f"{where}.links[{index}]") for index, link in enumerate(raw))


def _condition(
    urgency: Urgency, value: object, fields: Mapping[str, FieldSpec], where: str
) -> tuple[str, ...]:
    names = _list(value, f"{where}.condition")
    if urgency is Urgency.NORMAL and names:
        raise TemplateTableError(f"{where}.condition: only an URGENT template has a condition")
    if len(set(map(str, names))) != len(names) or any(
        type(name) is not str
        or name not in fields
        or fields[name].kind not in CONDITION_FIELD_KINDS
        for name in names
    ):
        raise TemplateTableError(f"{where}.condition: names distinct ENUM, ID or FINGERPRINT8")
    return tuple(str(name) for name in names)


def _check_positions(spec: TemplateSpec, where: str) -> None:
    for piece in spec.subject:
        if piece.field is None:
            continue
        field = spec.fields.get(piece.field)
        if field is None or field.kind is not FieldKind.ENUM:
            raise TemplateTableError(f"{where}.subject: only ENUM fields, never free text")
        if spec.origin is not Origin.SBOX and any(map(mentions_safebox, field.values.values())):
            raise TemplateTableError(f"{where}.subject: an enum display names the safe box")
    for link in spec.links:
        for piece in link.url:
            field = None if piece.field is None else spec.fields.get(piece.field)
            if piece.field is not None and (
                field is None or field.kind not in {FieldKind.ENUM, FieldKind.ID}
            ):
                raise TemplateTableError(f"{where}.links: only ENUM or ID fields in a URL")
    for line in spec.lines:
        if any(piece.field is not None and piece.field not in spec.fields for piece in line):
            raise TemplateTableError(f"{where}.lines: a placeholder without a field")


def _check_usage(spec: TemplateSpec, where: str) -> None:
    every = (*spec.subject, *(p for line in spec.lines for p in line))
    every += tuple(p for link in spec.links for p in link.url)
    used = [piece.field for piece in every if piece.field is not None]
    unused = set(spec.fields) - set(used)
    if unused:
        raise TemplateTableError(f"{where}: unused fields {sorted(unused)}")
    ai = [name for name, field in spec.fields.items() if field.kind is FieldKind.AI_TEXT]
    if ai and (spec.template_id not in AI_TEXT_TEMPLATES or len(ai) != 1 or used.count(ai[0]) != 1):
        raise TemplateTableError(f"{where}: AI_TEXT once, only in {sorted(AI_TEXT_TEMPLATES)}")


def _template(template_id: object, value: object) -> TemplateSpec:
    if type(template_id) is not str or _TEMPLATE_ID.fullmatch(template_id) is None:
        raise TemplateTableError(f"templates: template id {template_id!r} is not allowed")
    where = f"templates.{template_id}"
    table = _table(
        value,
        where,
        frozenset({"origin", "urgency", "subject", "lines", "fields"}),
        frozenset({"links", "condition"}),
    )
    origin = _member(Origin, table["origin"], f"{where}.origin")
    urgency = _member(Urgency, table["urgency"], f"{where}.urgency")
    fields = _fields(origin, table["fields"], where)
    spec = TemplateSpec(
        template_id=template_id,
        origin=origin,
        urgency=urgency,
        subject=_subject(origin, table["subject"], where),
        lines=_lines(origin, table["lines"], where),
        links=_links(origin, table.get("links", []), where),
        fields=fields,
        condition=_condition(urgency, table.get("condition", []), fields, where),
    )
    _check_positions(spec, where)
    _check_usage(spec, where)
    return spec


def parse_template_table(raw: bytes) -> TemplateTable:
    """The checked table from the bytes of templates.toml, or TemplateTableError."""
    if type(raw) is not bytes:
        raise TemplateTableError("templates.toml: not bytes")
    try:
        document = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise TemplateTableError("templates.toml: not UTF-8 TOML") from exc
    top = _table(document, "table", frozenset({"format", "footer", "templates"}))
    if type(top["format"]) is not int or top["format"] != TABLE_FORMAT:
        raise TemplateTableError(f"table: format must be {TABLE_FORMAT}")
    footer = _constant(top["footer"], "footer")
    templates = top["templates"]
    if type(templates) is not dict or not templates:
        raise TemplateTableError("templates: no template")
    return TemplateTable(
        sha256=hashlib.sha256(raw).hexdigest(),
        footer=footer,
        templates=MappingProxyType(
            {template_id: _template(template_id, spec) for template_id, spec in templates.items()}
        ),
    )


def load_template_table() -> TemplateTable:
    """The packaged table (mail/data/templates.toml)."""
    return parse_template_table(TEMPLATES_PATH.read_bytes())


# --- rendering ------------------------------------------------------------------------------------


def _decimal_ok(field: FieldSpec, value: str) -> bool:
    match = _DECIMAL.fullmatch(value)
    if match is None:
        return False
    sign, whole, fraction = match.groups()
    digits = fraction or ""
    if len(digits) > field.max_scale:
        return False
    if sign:
        return field.signed and (whole != "0" or digits.strip("0") != "")
    return True


def _utc_ok(value: str) -> bool:
    match = _UTC.fullmatch(value)
    if match is None:
        return False
    try:
        datetime(int(match["year"]), int(match["month"]), int(match["day"]), tzinfo=UTC)
    except ValueError:
        return False
    return True


def _pattern(field: FieldSpec) -> re.Pattern[str]:
    if field.kind is FieldKind.ID:
        return _NEVER if field.id_kind is None else ID_PATTERNS[field.id_kind]
    return _KIND_PATTERNS.get(field.kind, _NEVER)


def _value_ok(field: FieldSpec, value: str) -> bool:
    if field.kind is FieldKind.ENUM:
        return value in field.values
    if field.kind is FieldKind.DECIMAL:
        return _decimal_ok(field, value)
    if field.kind is FieldKind.UTC:
        return _utc_ok(value)
    if field.kind is FieldKind.AI_TEXT:
        return True
    return _pattern(field).fullmatch(value) is not None


def _values(spec: TemplateSpec, fields: object) -> dict[str, str]:
    if type(fields) is not dict or any(type(name) is not str for name in fields):
        raise MailSchemaError(MailSchemaReason.BAD_TYPE)
    if set(fields) - set(spec.fields):
        raise MailSchemaError(MailSchemaReason.EXTRA_FIELD)
    if set(spec.fields) - set(fields):
        raise MailSchemaError(MailSchemaReason.MISSING_FIELD)
    values: dict[str, str] = {}
    for name, field in spec.fields.items():
        value = fields[name]
        if type(value) is not str:
            raise MailSchemaError(MailSchemaReason.BAD_TYPE)
        if not _value_ok(field, value):
            raise MailSchemaError(MailSchemaReason.BAD_VALUE)
        values[name] = value
    return values


def _join(pieces: tuple[Piece, ...], shown: Mapping[str, str]) -> str:
    return "".join(piece.literal if piece.field is None else shown[piece.field] for piece in pieces)


def _render(
    spec: TemplateSpec, values: dict[str, str], *, include_amounts: bool
) -> tuple[RenderedMail, str]:
    """The mail as it will be shown, and the same mail with the raw AI text in its slot."""
    shown = {
        name: spec.fields[name].values[value] if spec.fields[name].kind is FieldKind.ENUM else value
        for name, value in values.items()
    }
    raw = dict(shown)
    refusal = None
    for name, field in spec.fields.items():
        if field.kind is FieldKind.AI_TEXT:
            sanitized = sanitize_ai_text(values[name])
            shown[name] = sanitized.text
            refusal = sanitized.refusal
    money = {name for name, field in spec.fields.items() if field.money}
    kept = tuple(
        line for line in spec.lines if include_amounts or all(p.field not in money for p in line)
    )
    links = tuple((link.label, _join(link.url, values)) for link in spec.links)
    condition_key = None
    if spec.urgency is Urgency.URGENT:
        parts = (f"{name}={values[name]}" for name in spec.condition)
        condition_key = "|".join(parts) or NO_CONDITION_KEY
    mail = RenderedMail(
        template_id=spec.template_id,
        origin=spec.origin,
        urgency=spec.urgency,
        subject=_join(spec.subject, shown),
        lines=tuple(_join(line, shown) for line in kept),
        links=links,
        condition_key=condition_key,
        ai_text_refusal=refusal,
    )
    raw_text = "\n".join(
        (
            _join(spec.subject, raw),
            *(_join(line, raw) for line in kept),
            *(f"{label} {url}" for label, url in links),
        )
    )
    return mail, raw_text


def whole_text(mail: RenderedMail) -> str:
    """The whole rendered mail as one text: subject, lines and links, one per line."""
    return "\n".join((mail.subject, *mail.lines, *(f"{label} {url}" for label, url in mail.links)))


def _spec(table: TemplateTable, template_id: object) -> TemplateSpec:
    if type(table) is not TemplateTable:
        raise MailSchemaError(MailSchemaReason.BAD_TYPE)
    spec = table.templates.get(template_id) if type(template_id) is str else None
    if spec is None:
        raise MailSchemaError(MailSchemaReason.UNKNOWN_TEMPLATE)
    return spec


def render_mail_send(
    table: TemplateTable,
    actor: CoreMailActor,
    template_id: str,
    fields: dict[str, str],
    *,
    include_amounts: bool,
) -> MailSend:
    """mail.send from core or sictl: the rendered mail and its budget attempt, or MailSchemaError.

    The marker and link checks run on the whole mail twice: with the raw AI text in its slot and
    with what the slot finally shows; either finding refuses the whole mail."""
    if type(actor) is not CoreMailActor or type(include_amounts) is not bool:
        raise MailSchemaError(MailSchemaReason.BAD_TYPE)
    spec = _spec(table, template_id)
    if spec.origin is not _ORIGIN_OF_ACTOR[actor]:
        raise MailSchemaError(MailSchemaReason.WRONG_ORIGIN)
    values = _values(spec, fields)
    mail, raw_text = _render(spec, values, include_amounts=include_amounts)
    texts = (raw_text, whole_text(mail))
    if any(has_safebox_marker(text) for text in texts):
        raise MailSchemaError(MailSchemaReason.MARKER)
    if any(has_safebox_link(text) for text in texts):
        raise MailSchemaError(MailSchemaReason.SAFEBOX_LINK)
    attempt = CoreMailAttempt(
        actor=actor,
        urgent=spec.urgency is Urgency.URGENT,
        template_id=spec.template_id,
        condition_key=mail.condition_key,
    )
    return MailSend(mail=mail, attempt=attempt)


def render_own(
    table: TemplateTable, template_id: str, fields: dict[str, str], *, include_amounts: bool
) -> RenderedMail:
    """One of sbox's own mails (receipts, approvals, HALT); never reachable through mail.send."""
    if type(include_amounts) is not bool:
        raise MailSchemaError(MailSchemaReason.BAD_TYPE)
    spec = _spec(table, template_id)
    if spec.origin is not Origin.SBOX:
        raise MailSchemaError(MailSchemaReason.WRONG_ORIGIN)
    mail, _raw = _render(spec, _values(spec, fields), include_amounts=include_amounts)
    return mail
