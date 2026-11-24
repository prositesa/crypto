"""The closed e-mail templates and their rendering (task SI7; 4.17, ATK-14, CA-04, row :180).

Owner document: .cache/si-design/PLAN.md 4.17 ("Closed templates": a CLOSED schema per template_id
    in mail/data/templates.toml; enums, Decimal strings, ids and symbols by regex, UTC
    timestamps, at most one AI_TEXT field and only on the CORE promotion mail and the weekly
    report, always through the sanitizer; the subject, every link and every fixed line are
    template constants, and urgency comes from the template; any other field, or one that fails
    its type, refuses the whole mail (MAIL.SCHEMA)), "Every e-mail sbox sends carries his
    anti-phishing phrase in its first line" (ATK-10), the fixed footer, and 4.4 (mail.send: core
    and sictl only; fields never carry an address).

A CORE template (what core and sictl may send through mail.send) may not name the safe box nor
link to its page: the loader refuses such a constant, and the marker check refuses a CORE mail
whose rendered content (the subject, the fixed lines and the field values, folded) carries the
marker, so a mail.send can never imitate a safe-box mail.
"""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Final

from trader_safebox.mail.sanitize import carries_marker, sanitize
from trader_safebox.wire import Venue

TEMPLATES_PATH: Final = Path(__file__).resolve().parent / "data" / "templates.toml"
TEMPLATES_FORMAT: Final = 1
AI_TEXT_TEMPLATES: Final = frozenset({"CORE_PROMOTION", "WEEKLY_REPORT"})
PAGE_LINK: Final = re.compile(r"https://172\.31\.2\.2:844/[a-z/]{0,32}")
ADDRESS_NAMES: Final = frozenset(
    {
        "to", "cc", "bcc", "from", "sender", "recipient", "recipients", "reply_to", "address",
        "host", "smtp_host", "port", "smtp_port", "server", "mailbox", "email",
    }
)  # fmt: skip
"""Field names that would carry an address or a host: refused in any template and any mail."""
_INT_MAX: Final = 10**15
_PATTERNS: Final = MappingProxyType(
    {
        "DECIMAL": re.compile(r"-?[0-9]{1,18}(\.[0-9]{1,18})?"),
        "SHA256": re.compile(r"[0-9a-f]{64}"),
        "FPR8": re.compile(r"[0-9a-f]{8}"),
        "ID": re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}"),
        "SYMBOL": re.compile(r"[A-Z0-9]{2,20}(?:[-_/][A-Z0-9]{1,12}){0,2}"),
        "MASKED": re.compile(r"[A-Za-z0-9]{2,6}\.\.\.[A-Za-z0-9]{2,6}"),
    }
)
KINDS: Final = frozenset({"INT", "UTC_NS", "BOOL", "VENUE", "AI_TEXT", *_PATTERNS})


class Source(StrEnum):
    SBOX = "SBOX"
    CORE = "CORE"


class MailSchemaError(ValueError):
    """MAIL.SCHEMA: the whole mail is refused (recorded as a SECURITY_EVENT by the caller)."""

    code = "MAIL.SCHEMA"


class TemplateError(ValueError):
    """templates.toml is out of its closed form."""


@dataclass(frozen=True, slots=True)
class Template:
    template_id: str
    source: Source
    urgent: bool
    subject: str
    lines: tuple[str, ...]
    link: str
    condition: tuple[str, ...]
    fields: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class Rendered:
    """One mail as sent: the subject and the plain-text body (phrase first, footer last)."""

    template_id: str
    subject: str
    body: str


@dataclass(frozen=True, slots=True)
class Templates:
    footer: str
    no_phrase: str
    table: Mapping[str, Template]

    def get(self, template_id: object) -> Template:
        if type(template_id) is not str or template_id not in self.table:
            raise MailSchemaError("unknown template")
        return self.table[template_id]


def _strings(value: object, name: str) -> tuple[str, ...]:
    if not isinstance(value, list) or any(type(item) is not str for item in value):
        raise TemplateError(f"{name} is a list of strings")
    return tuple(value)


def _check_fields(template_id: str, fields: object) -> dict[str, str]:
    if not isinstance(fields, dict) or any(type(v) is not str for v in fields.values()):
        raise TemplateError(f"{template_id} fields map names to kinds")
    for name, kind in fields.items():
        if name in ADDRESS_NAMES:
            raise TemplateError(f"{template_id} field {name} would carry an address")
        if kind not in KINDS and not (kind.startswith("ENUM:") and len(kind) > len("ENUM:")):
            raise TemplateError(f"{template_id} field {name} has no kind")
        if kind == "AI_TEXT" and template_id not in AI_TEXT_TEMPLATES:
            raise TemplateError(f"{template_id} may not carry AI_TEXT")
    if sum(kind == "AI_TEXT" for kind in fields.values()) > 1:
        raise TemplateError(f"{template_id} carries at most one AI_TEXT field")
    return fields


def _template(template_id: str, row: object) -> Template:
    expected = {"source", "urgent", "subject", "lines", "link", "condition", "fields"}
    if not isinstance(row, dict) or set(row) != expected:
        raise TemplateError(f"{template_id} holds exactly its seven parts")
    fields = _check_fields(template_id, row["fields"])
    source = Source(str(row["source"]))
    link = row["link"]
    if type(link) is not str or type(row["subject"]) is not str or not row["subject"]:
        raise TemplateError(f"{template_id} subject and link are strings")
    if type(row["urgent"]) is not bool:
        raise TemplateError(f"{template_id} urgent is true or false")
    if link and PAGE_LINK.fullmatch(link) is None:
        raise TemplateError(f"{template_id} links only to the safe-box page")
    lines = _strings(row["lines"], f"{template_id} lines")
    condition = _strings(row["condition"], f"{template_id} condition")
    if not set(condition) <= set(fields):
        raise TemplateError(f"{template_id} condition names its own fields")
    if source is Source.CORE and (link or carries_marker("\n".join((row["subject"], *lines)))):
        raise TemplateError(f"{template_id} is a CORE template that names the safe box")
    return Template(
        template_id, source, row["urgent"], row["subject"], lines, link, condition,
        MappingProxyType(dict(fields)),
    )  # fmt: skip


def load(document: bytes | None = None) -> Templates:
    """templates.toml read strictly."""
    raw = TEMPLATES_PATH.read_bytes() if document is None else document
    try:
        loaded = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise TemplateError("templates.toml is not TOML") from None
    if set(loaded) != {"format", "footer", "no_phrase", "template"}:
        raise TemplateError("templates.toml holds exactly its four parts")
    if loaded["format"] != TEMPLATES_FORMAT:
        raise TemplateError("templates.toml is format 1")
    table = loaded["template"]
    if not isinstance(table, dict) or not table:
        raise TemplateError("templates.toml holds templates")
    return Templates(
        footer=str(loaded["footer"]),
        no_phrase=str(loaded["no_phrase"]),
        table=MappingProxyType({tid: _template(tid, row) for tid, row in table.items()}),
    )


def _value(kind: str, value: object) -> str:
    """The field as text, or MailSchemaError when it is not of its kind."""
    if kind in {"INT", "UTC_NS"}:
        if type(value) is not int or not 0 <= value <= (
            2**63 - 1 if kind == "UTC_NS" else _INT_MAX
        ):
            raise MailSchemaError(kind)
        return str(value)
    if kind == "BOOL":
        if type(value) is not bool:
            raise MailSchemaError(kind)
        return "نعم" if value else "لا"
    if type(value) is not str:
        raise MailSchemaError(kind)
    return _text(kind, value)


def _text(kind: str, value: str) -> str:
    if kind == "VENUE":
        if value not in {venue.value for venue in Venue}:
            raise MailSchemaError(kind)
        return value
    if kind == "AI_TEXT":
        return sanitize(value)
    if kind.startswith("ENUM:"):
        if value not in kind.removeprefix("ENUM:").split(","):
            raise MailSchemaError(kind)
        return value
    if _PATTERNS[kind].fullmatch(value) is None:
        raise MailSchemaError(kind)
    if kind == "DECIMAL":
        try:
            Decimal(value)
        except InvalidOperation:
            raise MailSchemaError(kind) from None
    return value


def checked_fields(template: Template, fields: object) -> dict[str, str]:
    """Every field of the closed schema, each of its kind; nothing else."""
    if not isinstance(fields, dict) or set(fields) != set(template.fields):
        raise MailSchemaError("fields outside the closed schema")
    if ADDRESS_NAMES & set(fields):
        raise MailSchemaError("a field carrying an address")
    raw = "\n".join(value for value in fields.values() if type(value) is str)
    if template.source is Source.CORE and carries_marker(raw):
        raise MailSchemaError("the safe-box marker in a CORE mail")  # before any sanitizing
    return {name: _value(kind, fields[name]) for name, kind in template.fields.items()}


def condition_key(template: Template, fields: Mapping[str, str]) -> str:
    """The URGENT condition: the template and its condition fields."""
    return "|".join((template.template_id, *(fields[name] for name in template.condition)))


def render(
    templates: Templates, template: Template, fields: Mapping[str, str], phrase: str | None
) -> Rendered:
    """Phrase first, then the fixed lines, the fields, the link and the fixed footer."""
    content = [*template.lines, *(f"{name}: {fields[name]}" for name in template.fields)]
    if template.source is Source.CORE and carries_marker("\n".join((template.subject, *content))):
        raise MailSchemaError("the safe-box marker in a CORE mail")
    body = [phrase or templates.no_phrase, "", *content]
    if template.link:
        body += ["", template.link]
    body += ["", templates.footer]
    return Rendered(template.template_id, template.subject, "\n".join(body))
