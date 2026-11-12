# Standalone deploy tests use the existing namespace convention.
# ruff: noqa: INP001
"""FN33 static rules over RouterOS script TEXT, proven on synthetic controls only.

The RouterOS kit itself (deploy/router/routeros/*.rsc and its README) is NOT delivered and NOT
accepted by this file: it waits for SI9 and the user's RS0 readings. While that directory is
absent the last test asserts exactly that absence; the day the kit lands the same test applies
every rule below to it. Nothing here runs a script, reaches a router or proves RouterOS syntax.

Rules (P17 plan FN33 "Static tests" and AMENDMENT 3 FN33). Each takes text and returns a tuple
of ``(code, line)`` findings; line 0 means the whole text:

* ``rule_well_formed``: quotes and groups balance (the other rules rely on that parse);
* ``rule_script_policy``: every ``/system/script add|set`` carrying ``source=`` carries ``policy=``;
* ``rule_show_sensitive``: no ``show-sensitive``;
* ``rule_file_nvme1``: no ``/file`` operation naming nvme1 (one finding per line);
* ``rule_ip_literal``, ``rule_secret_value``, ``rule_email_address``: no IPv4/IPv6 literal, token,
  password value or e-mail address (matches end at token boundaries); a secret-named value may be
  a $variable, a <placeholder>, an empty string, or a [...] or (...) expression read whole that
  holds no quoted literal;
* ``rule_start_order`` / ``rule_stop_order``: trader-sbox, trader-vps, trader-brain,
  trader-workshop and the exact reverse;
* ``rule_container_add``: every container add is named and carries ``start-on-boot=no``; the two
  new containers also carry ``restart-policy=on-failure``;
* ``rule_container_set``: no ``/container set`` gives start-on-boot any value but ``no``, nor a new
  container a restart-policy other than ``on-failure``; the target of a set is every trader-*
  name in it, and a set naming none ([find], $variable, number) counts as reaching a new one.

Statements are read with their menu. A line that starts with ``/`` sets the menu for the relative
lines after it in the same group. Every {...}, [...] and (...) group is read in the menu of the
statement around it: ``:`` commands and expressions keep the enclosing menu, so ``/file`` then
``:foreach f in=[find ...] do={ remove $f }`` reads find and remove under /file; a menu command's
groups are read in its path without the last word (``/container/start [find ...]`` reads find under
/container). A statement that starts with a group, a quoted string or a $variable has no head.

Known limits:

* a ``/system/script add`` nested inside a QUOTED source string is not parsed (a braced source
  is), so the policy and order rules do not see into it;
* a ``/`` command line also sets the menu for the relative lines after it, so ``/container/set ...``
  then ``add ...`` reads as container/set/add, not as a container add;
* a braced ``source={...}`` or ``on-event={...}`` body is read in the menu where it is written,
  not in the root menu the script later runs in;
* an unquoted value of a secret-named ``:local``/``:global``/``:set`` and a ``/container/envs``
  ``value=`` whose ``key=`` names a secret are not flagged; a [...] or (...) value is read only to
  the end of its line; lowercase hex digests are not treated as tokens.
"""

from __future__ import annotations

import inspect
import ipaddress
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = Path(__file__).resolve().parents[3]
KIT_RELATIVE = "deploy/router/routeros"
KIT_SCRIPTS = (
    "alert.rsc",
    "start-trader.rsc",
    "stop-trader.rsc",
    "upgrade.rsc",
    "ups.rsc",
    "watch.rsc",
)
KIT_README = "README.md"
START_ORDER = ("trader-sbox", "trader-vps", "trader-brain", "trader-workshop")
STOP_ORDER = ("trader-workshop", "trader-brain", "trader-vps", "trader-sbox")
NEW_CONTAINERS = frozenset({"trader-sbox", "trader-workshop"})

Finding = tuple[str, int]
KitFinding = tuple[str, str, int]

_GROUPS = {"{": "}", "[": "]", "(": ")"}
_SECRET_WORDS = r"(?:password|passwd|passphrase|secret|token|private-key|api-key)"
_SHOW_SENSITIVE = re.compile(r"(?<![\w-])show-sensitive(?![\w-])")
_NVME1 = re.compile(r"(?<![0-9A-Za-z])nvme1(?![0-9A-Za-z])")
_TRADER_NAME = re.compile(r"(?<![\w-])(trader-[a-z0-9]+(?:-[a-z0-9]+)*)(?![\w-])")
_IPV4 = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w|\.\d)")
_IPV6 = re.compile(r"(?<![0-9A-Za-z:.])[0-9A-Fa-f:]*:[0-9A-Fa-f:.]*[0-9A-Fa-f:](?![0-9A-Za-z:])")
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![\w-])")
_SECRET_PARAM = re.compile(
    rf"(?<![\w-])[\w-]*{_SECRET_WORDS}="
    r"""(?P<value>"(?:[^"\\]|\\.)*"|<[^<>]*>|[^\s;`\]\)\}]*)""",
    re.IGNORECASE,
)
_SECRET_ALLOWED = re.compile(r"""|""|<[^<>]+>|\$[A-Za-z0-9_]+""")
_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
_SECRET_VARIABLE = re.compile(
    rf""":(?:local|global|set)\s+\$?[\w-]*{_SECRET_WORDS}\s+"(?:[^"\\]|\\.)+\"""",
    re.IGNORECASE,
)
_TOKEN_RUN = re.compile(r"(?<![A-Za-z0-9+/_=-])[A-Za-z0-9+/_-]{32,}(?![A-Za-z0-9+/_-])")


@dataclass(frozen=True)
class Word:
    """One blank-separated word; ``key`` is set for ``key=value`` typed outside quotes."""

    text: str
    key: str | None
    plain: bool

    @property
    def value(self) -> str:
        return self.text[len(self.key) + 1 :] if self.key is not None else self.text


@dataclass(frozen=True)
class Statement:
    """One command; ``head`` is its menu path and verb, with the inherited menu in front.

    A statement whose first word is not a plain word (an expression that starts with a group, a
    quoted string or a $variable) runs no menu command: its head is empty.
    """

    line: int
    offset: int
    head: tuple[str, ...]
    words: tuple[Word, ...]
    raw: str

    def values(self, key: str) -> tuple[str, ...]:
        return tuple(word.value for word in self.words if word.key == key)


def _head(words: tuple[Word, ...]) -> tuple[str, ...]:
    parts: list[str] = []
    for word in words:
        if word.key is not None or not word.plain or word.text.startswith("$"):
            break
        parts.extend(part for part in word.text.split("/") if part)
    return tuple(parts)


def _menu(words: list[Word], context: tuple[str, ...]) -> tuple[str, ...]:
    """The menu a group is read in, from the words of its statement before the group.

    ':' commands (:foreach, :if, :do, :while) and expressions keep the enclosing menu, so their
    [find ...] calls and do={...} bodies resolve there. The groups of a menu command are read in
    the menu of its verb: '/container/start [find ...]' reads find under /container.
    """
    own = _head(tuple(words))
    if not own or words[0].text.startswith(":"):
        return context
    path = own if words[0].text.startswith("/") else context + own
    return path[:-1]


class _Scanner:
    """Split RouterOS text into statements, entering {...}, [...] and (...) groups.

    Every group is read in the menu of the statement around it (``_menu``), never from the root.
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0
        self.line = 1
        self.statements: list[Statement] = []
        self.errors: list[Finding] = []
        self._block("", ())

    def _block(self, closer: str, context: tuple[str, ...]) -> None:
        text = self.text
        while self.pos < len(text):
            char = text[self.pos]
            if char == closer:
                return
            if char in " \t\r\n;":
                self.line += char == "\n"
                self.pos += 1
            elif char == "#":
                end = text.find("\n", self.pos)
                self.pos = len(text) if end < 0 else end
            else:
                context = self._statement(closer, context)

    def _statement(self, closer: str, context: tuple[str, ...]) -> tuple[str, ...]:
        start = self.pos
        line = self.line
        words = self._words(closer, context)
        if not words:
            return context
        own = _head(words)
        first = words[0].text
        if first.startswith("/"):
            context = own
        head = context + own if own and not first.startswith(("/", ":")) else own
        self.statements.append(Statement(line, start, head, words, self.text[start : self.pos]))
        return context

    def _quoted(self) -> str:
        text = self.text
        opened = self.line
        self.pos += 1
        content: list[str] = []
        while self.pos < len(text):
            char = text[self.pos]
            if char == "\\" and self.pos + 1 < len(text):
                char = text[self.pos + 1]
                self.pos += 1
            elif char == '"':
                self.pos += 1
                return "".join(content)
            self.line += char == "\n"
            content.append(char)
            self.pos += 1
        self.errors.append(("UNTERMINATED_QUOTE", opened))
        return "".join(content)

    def _group(self, opener: str, context: tuple[str, ...]) -> str:
        text = self.text
        start = self.pos
        opened = self.line
        self.pos += 1
        self._block(_GROUPS[opener], context)
        if self.pos < len(text):
            self.pos += 1
        else:
            self.errors.append(("UNBALANCED_GROUP", opened))
        return text[start : self.pos]

    def _words(self, closer: str, context: tuple[str, ...]) -> tuple[Word, ...]:
        text = self.text
        words: list[Word] = []
        word = _WordParts()
        while self.pos < len(text):
            char = text[self.pos]
            if char == "\\" and text.startswith(("\n", "\r\n"), self.pos + 1):
                self.pos = text.index("\n", self.pos) + 1
                self.line += 1
                word = word.flush(words)
            elif char in "\n;" or char == closer:
                break
            elif char in " \t\r":
                word = word.flush(words)
                self.pos += 1
            elif char == '"':
                word.opaque(self._quoted())
            elif char in _GROUPS:
                word.opaque(self._group(char, _menu(words, context)))
            else:
                if char in "}])":
                    self.errors.append(("UNBALANCED_GROUP", self.line))
                word.bare(char)
                self.pos += 1
        word.flush(words)
        return tuple(words)


@dataclass
class _WordParts:
    """The word being read: bare characters plus quoted or grouped (opaque) pieces."""

    parts: list[str] = field(default_factory=list)
    key: str | None = None
    plain: bool = True
    started: bool = False

    def bare(self, char: str) -> None:
        if char == "=" and self.key is None and self.plain:
            self.key = "".join(self.parts)
        self.parts.append(char)
        self.started = True

    def opaque(self, piece: str) -> None:
        self.parts.append(piece)
        self.plain = False
        self.started = True

    def flush(self, words: list[Word]) -> _WordParts:
        if self.started:
            words.append(Word("".join(self.parts), self.key, self.plain))
        return _WordParts()


def _statements(text: str) -> tuple[Statement, ...]:
    return tuple(sorted(_Scanner(text).statements, key=lambda item: item.offset))


def _lines(text: str) -> list[tuple[int, str]]:
    return list(enumerate(text.split("\n"), 1))


def _is_ipv4(candidate: str) -> bool:
    return all(int(part) <= 255 for part in candidate.split("."))


def _is_ipv6(candidate: str) -> bool:
    try:
        ipaddress.IPv6Address(candidate)
    except ValueError:
        return False
    return True


def _is_token_shaped(candidate: str) -> bool:
    return (
        any(char.isdigit() for char in candidate)
        and any(char.islower() for char in candidate)
        and any(char.isupper() for char in candidate)
    )


def rule_well_formed(text: str) -> tuple[Finding, ...]:
    return tuple(sorted(_Scanner(text).errors, key=lambda item: (item[1], item[0])))


def rule_script_policy(text: str) -> tuple[Finding, ...]:
    found: list[Finding] = []
    for statement in _statements(text):
        if statement.head[:2] != ("system", "script"):
            continue
        if not {"add", "set"} & set(statement.head[2:]):
            continue
        keys = {word.key for word in statement.words}
        if "source" in keys and "policy" not in keys:
            found.append(("SCRIPT_SOURCE_WITHOUT_POLICY", statement.line))
    return tuple(found)


def rule_show_sensitive(text: str) -> tuple[Finding, ...]:
    found: list[Finding] = []
    for number, line in _lines(text):
        if _SHOW_SENSITIVE.search(line):
            found.append(("SHOW_SENSITIVE", number))
    return tuple(found)


def rule_file_nvme1(text: str) -> tuple[Finding, ...]:
    # '/file/remove [find where name~"nvme1/x"]' holds two /file statements on one line (the
    # command and the find read in its menu): one finding per line.
    return tuple(
        dict.fromkeys(
            ("FILE_OPERATION_ON_NVME1", statement.line)
            for statement in _statements(text)
            if statement.head[:1] == ("file",) and _NVME1.search(statement.raw)
        )
    )


def rule_ip_literal(text: str) -> tuple[Finding, ...]:
    found: list[Finding] = []
    for number, line in _lines(text):
        if any(_is_ipv4(match.group()) for match in _IPV4.finditer(line)):
            found.append(("IPV4_LITERAL", number))
        if any(_is_ipv6(match.group()) for match in _IPV6.finditer(line)):
            found.append(("IPV6_LITERAL", number))
    return tuple(found)


def _whole_value(text: str) -> str:
    """``text`` to the end of its first word, with nested groups and quoted strings read whole."""
    closers: list[str] = []
    position = 0
    while position < len(text):
        char = text[position]
        if char == '"':
            quoted = _QUOTED.match(text, position)
            position = quoted.end() if quoted else len(text)
            continue
        if char in _GROUPS:
            closers.append(_GROUPS[char])
        elif closers and char == closers[-1]:
            closers.pop()
        elif not closers and (char.isspace() or char in ";}])"):
            break
        position += 1
    return text[:position]


def _value_of(line: str, match: re.Match[str]) -> str:
    """A secret-named parameter's value; a [...] or (...) value is read whole, to its closer."""
    value = match.group("value")
    if not value.startswith(("[", "(")):
        return value
    return _whole_value(line[match.start("value") :])


def _secret_allowed(value: str) -> bool:
    """A $variable, a <placeholder>, an empty string, or an expression with no quoted literal."""
    if value.startswith(("[", "(")):
        stripped = value.replace('""', "")  # an empty string holds no secret
        return '"' not in stripped
    return _SECRET_ALLOWED.fullmatch(value) is not None


def rule_secret_value(text: str) -> tuple[Finding, ...]:
    found: list[Finding] = []
    for number, line in _lines(text):
        literal = any(
            not _secret_allowed(_value_of(line, match)) for match in _SECRET_PARAM.finditer(line)
        )
        if literal or _SECRET_VARIABLE.search(line):
            found.append(("SECRET_VALUE_LITERAL", number))
        if any(_is_token_shaped(match.group()) for match in _TOKEN_RUN.finditer(line)):
            found.append(("TOKEN_SHAPED_LITERAL", number))
    return tuple(found)


def rule_email_address(text: str) -> tuple[Finding, ...]:
    found: list[Finding] = []
    for number, line in _lines(text):
        if _EMAIL.search(line):
            found.append(("EMAIL_ADDRESS", number))
    return tuple(found)


def _container_order(
    text: str, verb: str, expected: tuple[str, ...], code: str
) -> tuple[Finding, ...]:
    """The named ``/container <verb>`` statements, in text order, equal ``expected`` exactly."""
    last = 0
    position = 0
    for statement in _statements(text):
        if statement.head[:2] != ("container", verb):
            continue
        match = _TRADER_NAME.search(statement.raw)
        name = match.group(1) if match else ""
        if position >= len(expected) or name != expected[position]:
            return ((code, statement.line),)
        position += 1
        last = statement.line
    return () if position == len(expected) else ((code, last),)


def rule_start_order(text: str) -> tuple[Finding, ...]:
    return _container_order(text, "start", START_ORDER, "START_ORDER_MISMATCH")


def rule_stop_order(text: str) -> tuple[Finding, ...]:
    return _container_order(text, "stop", STOP_ORDER, "STOP_ORDER_MISMATCH")


def rule_container_add(text: str) -> tuple[Finding, ...]:
    found: list[Finding] = []
    for statement in _statements(text):
        # Only a container creation: sub-menu adds (/container/mounts/add, envs/add) are not.
        if statement.head[:2] != ("container", "add"):
            continue
        names = statement.values("name")
        name = names[-1] if names else ""
        if not name:
            found.append(("CONTAINER_ADD_NAME", statement.line))
        if statement.values("start-on-boot") != ("no",):
            found.append(("CONTAINER_ADD_START_ON_BOOT", statement.line))
        if name in NEW_CONTAINERS and statement.values("restart-policy") != ("on-failure",):
            found.append(("CONTAINER_ADD_RESTART_POLICY", statement.line))
    return tuple(found)


def rule_container_set(text: str) -> tuple[Finding, ...]:
    """A later set keeps the AMENDMENT 3 flags: start-on-boot no, new containers on-failure."""
    found: list[Finding] = []
    for statement in _statements(text):
        if statement.head[:2] != ("container", "set"):
            continue
        boot = statement.values("start-on-boot")
        if boot and boot != ("no",):
            found.append(("CONTAINER_SET_START_ON_BOOT", statement.line))
        # The target is every trader-* name in the set; a set naming none ([find], $c, a
        # number) may reach a new container.
        names = set(_TRADER_NAME.findall(statement.raw))
        reaches_new = bool(names & NEW_CONTAINERS) or not names
        policy = statement.values("restart-policy")
        if policy and policy != ("on-failure",) and reaches_new:
            found.append(("CONTAINER_SET_RESTART_POLICY", statement.line))
    return tuple(found)


TEXT_RULES = (rule_ip_literal, rule_secret_value, rule_email_address)
SCRIPT_RULES = (
    rule_well_formed,
    rule_script_policy,
    rule_show_sensitive,
    rule_file_nvme1,
    rule_container_add,
    rule_container_set,
    *TEXT_RULES,
)


def rules_for(name: str) -> tuple[Callable[[str], tuple[Finding, ...]], ...]:
    """The rules of one kit file: text rules for the README, script rules plus its order rule."""
    if name == KIT_README:
        return TEXT_RULES
    order = {"start-trader.rsc": (rule_start_order,), "stop-trader.rsc": (rule_stop_order,)}
    return SCRIPT_RULES + order.get(name, ())


def discover_kit(root: Path) -> tuple[Path, ...]:
    """Every deploy/router/routeros/*.rsc under ``root``; empty only says nothing was found."""
    directory = root / KIT_RELATIVE
    if not directory.is_dir():
        return ()
    return tuple(sorted(directory.glob("*.rsc")))


def kit_findings(root: Path) -> tuple[KitFinding, ...]:
    """Apply the rules to a kit tree; an absent or incomplete kit is a finding, never a pass."""
    directory = root / KIT_RELATIVE
    if not directory.is_dir():
        return (("KIT_ABSENT", KIT_RELATIVE, 0),)
    scripts = discover_kit(root)
    present = {path.name for path in scripts}
    readme = directory / KIT_README
    found: list[KitFinding] = [
        ("KIT_FILE_MISSING", name, 0) for name in KIT_SCRIPTS if name not in present
    ]
    if not readme.is_file():
        found.append(("KIT_FILE_MISSING", KIT_README, 0))
    for path in (*scripts, *([readme] if readme.is_file() else [])):
        text = path.read_text(encoding="utf-8")
        for rule in rules_for(path.name):
            found.extend((code, path.name, line) for code, line in rule(text))
    return tuple(found)


# --- synthetic controls -------------------------------------------------------------------------
# Hostile literals are assembled at run time so no address, mailbox or secret-shaped string is
# stored in the repository. Addresses use the documentation ranges (RFC 5737, RFC 3849).

_DOC_IPV4 = ".".join(str(octet) for octet in (192, 0, 2, 7))
_DOC_IPV6 = ":".join(format(group, "x") if group else "" for group in (0x2001, 0xDB8, 0, 1))
_DOC_EMAIL = f"ops{chr(64)}example{chr(46)}org"
_FAKE_VALUE = f"fixture{chr(45)}value"
_FAKE_TOKEN = "Ab3dE6" * 6
_HEX_DIGEST = "0a1b2c3d" * 8

HEALTHY_START = """\
# synthetic start script (a control, not the kit)
:local waited 0
:while ([:len [/disk find where slot="nvme1"]] = 0 && $waited < 180) do={
    :delay 1s
    :set waited ($waited + 1)
}
/container/start [find where name="trader-sbox"]
:delay 60s
/container/start [find where name="trader-vps"]
:delay 20s
/container start [find where name=trader-brain]
:delay 60s
/container/start [find where name="trader-workshop"]
"""

HEALTHY_STOP = """\
# synthetic stop script (a control, not the kit)
/container/stop [find where name="trader-workshop"]
:delay 15s
/container/stop [find where name="trader-brain"]
:delay 15s
/container stop [find where name=trader-vps]
:delay 15s
/container/stop [find where name="trader-sbox"]
"""

HEALTHY_SCRIPTS = (
    """\
/system/script add name="start-trader" policy=read,write,test,password,sensitive \\
    dont-require-permissions=no source="/log info \\"policy=none inside a string\\""
/system script
add name=watch policy=read,test source={
    /log info "tick"
}
set [find where name=watch] comment="no source here"
:foreach s in=[find where name=watch] do={ set $s policy=read,test source="/log info tick" }
/system/scheduler add name=watch-every-minute interval=00:01:00 on-event=watch
"""
    f"""\
# RouterOS 7.25.1, build 1.2.3.4.5, bridge AA:BB:CC:DD:EE:FF, digest {_HEX_DIGEST}
/file print
/file/remove [find where name="flash/old-export.rsc"]
/file print where name~"nvme10"
/file
:foreach f in=[find where name~"flash/old"] do={{ remove $f }}
:if ([:len [/disk find where slot="nvme1"]] = 0) do={{ /log error "nvme1 is missing" }}
/log info "see /file later: nvme1 untouched; never use show-sensitive-like flags"
/tool/e-mail set tls=starttls password=$mailPassword
/tool/e-mail/send to=$alertTo subject="CRITICAL queued@$n"
:global alertToken
:local password ""
:local tokenState "idle"
# set password=<the second app password> by hand; password=[:tostr $entered] also passes
/container/add name="trader-sbox" file=nvme1/trader-sbox.tar root-dir=nvme1/sbox/root \\
    start-on-boot=no restart-policy=on-failure logging=yes
/container add name=trader-workshop root-dir=nvme1/workshop/root start-on-boot="no" \\
    restart-policy=on-failure
/container/add name=trader-vps root-dir=nvme1/vps/root2 start-on-boot=no
/container/set [find where name=trader-vps] memory-high=5G
/container/set [find where name="trader-sbox"] start-on-boot=no restart-policy=on-failure
/container
set [find where name=trader-workshop] restart-policy=on-failure
:if ($brainWanted) do={{ add name=trader-brain root-dir=nvme1/brain/root2 start-on-boot=no }}
/container/mounts/add name=sbox-data src=/nvme1/sbox/data dst=/data
/container/envs/add list=sbox key=HOSTNAME value=trader-sbox
/container mounts
add name=workshop-data src=/nvme1/sbox/data dst=/data
/container envs add list=workshop key=HOSTNAME value=trader-workshop
"""
)

HEALTHY_README = """\
# RouterOS kit (synthetic control text, not the kit)

RUN: import start-trader.rsc, then set `password=` by hand (password=<app password>).
DO NOT RUN: anything that prints secrets. RouterOS 7.25.1; scheduler interval 00:01:00.
"""


@dataclass(frozen=True)
class Control:
    """Healthy text passes; hostile text yields exactly ``expected``; the mutant breaks that.

    The mutation edits ``rule`` itself, or the helper ``via`` that the rule calls (the scanner or
    a value helper); see ``_mutant``.
    """

    name: str
    rule: Callable[[str], tuple[Finding, ...]]
    healthy: str
    hostile: str
    expected: tuple[Finding, ...]
    mutation: tuple[str, str]
    via: Callable[..., Any] | None = None


def _appended(
    name: str,
    rule: Callable[[str], tuple[Finding, ...]],
    code: str,
    line: str,
    mutation: tuple[str, str],
    *,
    at: int = 0,
    via: Callable[..., Any] | None = None,
) -> Control:
    """A control whose hostile text is the healthy script plus one statement at its end."""
    number = HEALTHY_SCRIPTS.count("\n") + 1 + at
    hostile = HEALTHY_SCRIPTS + line + "\n"
    return Control(name, rule, HEALTHY_SCRIPTS, hostile, ((code, number),), mutation, via)


def _swapped(text: str, first: str, second: str) -> str:
    return text.replace(first, "\0").replace(second, first).replace("\0", second)


_POLICY_MUTATION = ('"policy" not in keys', '"policy" in keys')
_SECRET_MUTATION = ("not _secret_allowed(", "_secret_allowed(")
_START_MUTATION = ("START_ORDER,", "STOP_ORDER,")
_STOP_MUTATION = ("STOP_ORDER,", "START_ORDER,")
# A group starts from the root menu again: the defect the r1d re-review measured.
_GROUP_RESET = ("self._block(_GROUPS[opener], context)", "self._block(_GROUPS[opener], ())")

CONTROLS = (
    _appended(
        "quote",
        rule_well_formed,
        "UNTERMINATED_QUOTE",
        '/log info "never closed',
        ("_Scanner(text).errors", "_Scanner(text).errors[:0]"),
    ),
    _appended(
        "group",
        rule_well_formed,
        "UNBALANCED_GROUP",
        ":if (true) do={ /log info x",
        ("_Scanner(text).errors", "_Scanner(text).errors[:0]"),
    ),
    _appended(
        "stray-closer",
        rule_well_formed,
        "UNBALANCED_GROUP",
        "/log info x }",
        ("_Scanner(text).errors", "_Scanner(text).errors[:0]"),
    ),
    _appended(
        "policy-add",
        rule_script_policy,
        "SCRIPT_SOURCE_WITHOUT_POLICY",
        '/system/script add name=bad source="/log info \\"policy=read\\""',
        _POLICY_MUTATION,
    ),
    _appended(
        "policy-set-under-menu",
        rule_script_policy,
        "SCRIPT_SOURCE_WITHOUT_POLICY",
        "/system script\nset [find where name=watch] source={ /log info x }",
        _POLICY_MUTATION,
        at=1,
    ),
    _appended(
        "policy-set-in-foreach-body",
        rule_script_policy,
        "SCRIPT_SOURCE_WITHOUT_POLICY",
        '/system script\n:foreach s in=[find] do={ set $s source="x" }',
        _GROUP_RESET,
        at=1,
        via=_Scanner,
    ),
    _appended(
        "show-sensitive",
        rule_show_sensitive,
        "SHOW_SENSITIVE",
        "/export show-sensitive",
        ("if _SHOW_SENSITIVE.search(line)", "if not _SHOW_SENSITIVE.search(line)"),
    ),
    _appended(
        "file-nvme1",
        rule_file_nvme1,
        "FILE_OPERATION_ON_NVME1",
        '/file/remove [find where name~"nvme1/vps/old"]',
        ('== ("file",)', '!= ("file",)'),
    ),
    _appended(
        "file-nvme1-under-menu",
        rule_file_nvme1,
        "FILE_OPERATION_ON_NVME1",
        "/file\nremove nvme1/test/old.tar",
        ('== ("file",)', '!= ("file",)'),
        at=1,
    ),
    _appended(
        "file-nvme1-in-foreach-find",
        rule_file_nvme1,
        "FILE_OPERATION_ON_NVME1",
        '/file\n:foreach f in=[find where name~"nvme1/x"] do={ remove $f }',
        _GROUP_RESET,
        at=1,
        via=_Scanner,
    ),
    _appended(
        "ipv4",
        rule_ip_literal,
        "IPV4_LITERAL",
        f"/ip/route add gateway={_DOC_IPV4}.",
        ("any(_is_ipv4(match.group())", "any(not _is_ipv4(match.group())"),
    ),
    _appended(
        "ipv6",
        rule_ip_literal,
        "IPV6_LITERAL",
        f"# reach it at {_DOC_IPV6}/64",
        ("any(_is_ipv6(match.group())", "any(not _is_ipv6(match.group())"),
    ),
    _appended(
        "password-value",
        rule_secret_value,
        "SECRET_VALUE_LITERAL",
        f"/tool/e-mail set password={_FAKE_VALUE}",
        _SECRET_MUTATION,
    ),
    _appended(
        "secret-variable",
        rule_secret_value,
        "SECRET_VALUE_LITERAL",
        f':local apiToken "{_FAKE_VALUE}"',
        _SECRET_MUTATION,
    ),
    _appended(
        "secret-in-parentheses",
        rule_secret_value,
        "SECRET_VALUE_LITERAL",
        f'/tool/e-mail set password=("{_FAKE_VALUE}")',
        ("return '\"' not in stripped", "return True"),
        via=_secret_allowed,
    ),
    _appended(
        "secret-in-brackets",
        rule_secret_value,
        "SECRET_VALUE_LITERAL",
        f'/tool/e-mail set password=[:tostr "{_FAKE_VALUE}"]',
        ('if not value.startswith(("[", "(")):', "if True:"),
        via=_value_of,
    ),
    _appended(
        "token-shape",
        rule_secret_value,
        "TOKEN_SHAPED_LITERAL",
        f"# bearer {_FAKE_TOKEN}",
        ("any(_is_token_shaped(match.group())", "any(not _is_token_shaped(match.group())"),
    ),
    _appended(
        "email",
        rule_email_address,
        "EMAIL_ADDRESS",
        f"/tool/e-mail/send to={_DOC_EMAIL} subject=x",
        ("if _EMAIL.search(line)", "if not _EMAIL.search(line)"),
    ),
    Control(
        "start-swapped",
        rule_start_order,
        HEALTHY_START,
        _swapped(HEALTHY_START, "trader-sbox", "trader-vps"),
        (("START_ORDER_MISMATCH", 7),),
        _START_MUTATION,
    ),
    Control(
        "start-truncated",
        rule_start_order,
        HEALTHY_START,
        HEALTHY_START.rsplit("/container/start", 1)[0],
        (("START_ORDER_MISMATCH", 11),),
        _START_MUTATION,
    ),
    Control(
        "start-name-prefix",
        rule_start_order,
        HEALTHY_START,
        HEALTHY_START.replace("trader-brain", "trader-brain2"),
        (("START_ORDER_MISMATCH", 11),),
        _START_MUTATION,
    ),
    Control(
        "stop-swapped",
        rule_stop_order,
        HEALTHY_STOP,
        _swapped(HEALTHY_STOP, "trader-vps", "trader-sbox"),
        (("STOP_ORDER_MISMATCH", 6),),
        _STOP_MUTATION,
    ),
    Control(
        "stop-extra",
        rule_stop_order,
        HEALTHY_STOP,
        HEALTHY_STOP + '/container/stop [find where name="trader-vps"]\n',
        (("STOP_ORDER_MISMATCH", 9),),
        _STOP_MUTATION,
    ),
    _appended(
        "add-start-on-boot",
        rule_container_add,
        "CONTAINER_ADD_START_ON_BOOT",
        "/container/add name=trader-brain root-dir=nvme1/brain/root start-on-boot=yes",
        ('!= ("no",)', '== ("no",)'),
    ),
    _appended(
        "add-start-on-boot-missing",
        rule_container_add,
        "CONTAINER_ADD_START_ON_BOOT",
        "/container\nadd name=trader-brain root-dir=nvme1/brain/root",
        ('!= ("no",)', '== ("no",)'),
        at=1,
    ),
    _appended(
        "add-restart-policy",
        rule_container_add,
        "CONTAINER_ADD_RESTART_POLICY",
        "/container/add name=trader-sbox start-on-boot=no restart-policy=always",
        ('!= ("on-failure",)', '== ("on-failure",)'),
    ),
    _appended(
        "add-restart-policy-missing",
        rule_container_add,
        "CONTAINER_ADD_RESTART_POLICY",
        '/container/add name="trader-workshop" start-on-boot=no',
        ('!= ("on-failure",)', '== ("on-failure",)'),
    ),
    _appended(
        "add-not-sub-menu",
        rule_container_add,
        "CONTAINER_ADD_START_ON_BOOT",
        "/container add name=trader-brain root-dir=nvme1/brain/root",
        (
            'statement.head[:2] != ("container", "add")',
            'statement.head[:1] != ("container",) or "add" not in statement.head[1:]',
        ),
    ),
    _appended(
        "add-unnamed",
        rule_container_add,
        "CONTAINER_ADD_NAME",
        "/container/add root-dir=nvme1/x/root start-on-boot=no",
        ("if not name:", "if name:"),
    ),
    _appended(
        "add-in-if-body",
        rule_container_add,
        "CONTAINER_ADD_START_ON_BOOT",
        "/container\n:if (true) do={ add name=trader-brain }",
        _GROUP_RESET,
        at=1,
        via=_Scanner,
    ),
    _appended(
        "set-start-on-boot",
        rule_container_set,
        "CONTAINER_SET_START_ON_BOOT",
        "/container/set [find where name=trader-vps] start-on-boot=yes",
        ('boot != ("no",)', 'boot == ("no",)'),
    ),
    _appended(
        "set-restart-policy",
        rule_container_set,
        "CONTAINER_SET_RESTART_POLICY",
        '/container/set [find where name="trader-sbox"] restart-policy=always',
        ('policy != ("on-failure",)', 'policy == ("on-failure",)'),
    ),
    _appended(
        "set-restart-policy-unnamed",
        rule_container_set,
        "CONTAINER_SET_RESTART_POLICY",
        "/container\nset [find] restart-policy=always",
        (" or not names", ""),
        at=1,
    ),
)
_CONTROL_IDS = [control.name for control in CONTROLS]


def _holds(rule: Callable[[str], tuple[Finding, ...]], control: Control) -> bool:
    return rule(control.healthy) == () and rule(control.hostile) == control.expected


def _mutant(
    function: Callable[..., Any], old: str, new: str, *, via: Callable[..., Any] | None = None
) -> Callable[..., Any]:
    """The same function with one source fragment replaced (the fragment must be unique).

    With ``via`` the fragment is replaced in that helper (a function or the scanner class)
    instead, and ``_statements`` and ``function`` are compiled again beside the mutated helper,
    so the returned function calls it.
    """
    target = function if via is None else via
    source = inspect.getsource(target)
    assert source.count(old) == 1, (target.__name__, old)
    namespace = dict(globals())
    exec(compile(source.replace(old, new), "<mutant>", "exec"), namespace)  # noqa: S102
    callers: tuple[Callable[..., Any], ...] = () if via is None else (_statements, function)
    for caller in callers:
        exec(compile(inspect.getsource(caller), "<caller>", "exec"), namespace)  # noqa: S102
    mutant: Callable[..., Any] = namespace[function.__name__]
    assert mutant is not function
    assert namespace[target.__name__] is not target
    return mutant


def _write_kit(root: Path, **replaced: str) -> None:
    directory = root / KIT_RELATIVE
    directory.mkdir(parents=True)
    texts = dict.fromkeys(KIT_SCRIPTS, HEALTHY_SCRIPTS)
    texts["start-trader.rsc"] = HEALTHY_START
    texts["stop-trader.rsc"] = HEALTHY_STOP
    texts[KIT_README] = HEALTHY_README
    texts.update(replaced)
    for name, text in texts.items():
        (directory / name).write_text(text, encoding="utf-8", newline="\n")


def test_orders_are_the_plan_orders_and_exact_reverses() -> None:
    assert START_ORDER == ("trader-sbox", "trader-vps", "trader-brain", "trader-workshop")
    assert tuple(reversed(START_ORDER)) == STOP_ORDER
    assert frozenset({"trader-sbox", "trader-workshop"}) == NEW_CONTAINERS


def test_every_rule_function_is_applied_and_has_a_control() -> None:
    rules = {
        name: value
        for name, value in globals().items()
        if name.startswith("rule_") and inspect.isfunction(value)
    }
    applied = {*SCRIPT_RULES, *rules_for("start-trader.rsc"), *rules_for("stop-trader.rsc")}
    assert set(rules.values()) == applied
    assert len(rules) == 11
    assert {control.rule for control in CONTROLS} == applied
    assert len(set(_CONTROL_IDS)) == len(CONTROLS)
    assert set(rules_for(KIT_README)) == set(TEXT_RULES)


@pytest.mark.parametrize("control", CONTROLS, ids=_CONTROL_IDS)
def test_healthy_passes_and_hostile_yields_exactly_its_finding(control: Control) -> None:
    assert control.rule(control.healthy) == ()
    assert control.hostile != control.healthy
    assert control.rule(control.hostile) == control.expected
    assert len(control.expected) == 1


@pytest.mark.parametrize("control", CONTROLS, ids=_CONTROL_IDS)
def test_one_mutant_of_the_rule_turns_its_control_red(control: Control) -> None:
    assert _holds(control.rule, control)
    assert not _holds(_mutant(control.rule, *control.mutation, via=control.via), control)


@pytest.mark.parametrize("text", [HEALTHY_SCRIPTS, HEALTHY_START, HEALTHY_STOP])
def test_healthy_scripts_pass_every_script_rule(text: str) -> None:
    assert [(rule.__name__, rule(text)) for rule in SCRIPT_RULES if rule(text)] == []


def test_healthy_readme_passes_the_text_rules_and_hostile_text_does_not() -> None:
    assert [rule(HEALTHY_README) for rule in rules_for(KIT_README)] == [(), (), ()]
    hostile = HEALTHY_README + f"mail {_DOC_EMAIL} from {_DOC_IPV4}\npassword={_FAKE_VALUE}\n"
    assert [rule(hostile) for rule in rules_for(KIT_README)] == [
        (("IPV4_LITERAL", 5),),
        (("SECRET_VALUE_LITERAL", 6),),
        (("EMAIL_ADDRESS", 5),),
    ]


def test_scanner_reads_words_menus_continuations_and_nested_groups() -> None:
    text = '/system script\nadd name="a b" \\\n  source={\n /container/start x\n}\n# /file nvme1\n'
    statements = _statements(text)
    assert [(item.line, item.head) for item in statements] == [
        (1, ("system", "script")),
        (2, ("system", "script", "add")),
        (4, ("container", "start", "x")),
    ]
    assert statements[1].values("name") == ("a b",)
    assert [word.key for word in statements[1].words] == [None, "name", "source"]
    assert rule_file_nvme1(text) == ()


def test_container_sub_menu_adds_are_not_container_creations() -> None:
    lines = (
        "/container/mounts/add name=sbox-data src=/nvme1/sbox/data dst=/data",
        "/container/envs/add list=sbox key=HOSTNAME value=trader-sbox",
        "/container mounts\nadd name=x src=a dst=b",
        "/container envs add list=x key=K value=v",
    )
    assert [rule_container_add(line) for line in lines] == [(), (), (), ()]
    assert [_statements(line)[-1].head[:2] for line in lines] == [
        ("container", "mounts"),
        ("container", "envs"),
        ("container", "mounts"),
        ("container", "envs"),
    ]
    assert rule_container_add("/container\nadd name=x") == (("CONTAINER_ADD_START_ON_BOOT", 2),)


def test_groups_are_read_in_the_menu_of_the_statement_around_them() -> None:
    text = (
        "/file\n"
        ':foreach f in=[find where name~"x"] do={ remove $f }\n'
        '/container/start [find where name="trader-sbox"]\n'
        "/system script\n"
        "set [find where name=watch] comment=c\n"
        ":if ([:len [/disk find]] = 0) do={ :log info x }\n"
    )
    expected = [
        (1, ("file",)),
        (2, (":foreach", "f")),
        (2, ("file", "find", "where")),
        (2, ("file", "remove")),
        (3, ("container", "start")),
        (3, ("container", "find", "where")),
        (4, ("system", "script")),
        (5, ("system", "script", "set")),
        (5, ("system", "script", "find", "where")),
        (6, (":if",)),
        (6, ()),
        (6, (":len",)),
        (6, ("disk", "find")),
        (6, (":log", "info", "x")),
    ]
    assert [(item.line, item.head) for item in _statements(text)] == expected
    reset = _mutant(_statements, *_GROUP_RESET, via=_Scanner)
    heads = [(item.line, item.head) for item in reset(text)]
    assert heads[2] == (2, ("find", "where"))
    assert heads[3] == (2, ("remove",))
    assert heads[5] == (3, ("find", "where"))
    assert heads[8] == (5, ("find", "where"))


def test_container_set_reaches_a_new_container_or_an_unnamed_target() -> None:
    existing = "/container/set [find where name=trader-vps] restart-policy=always"
    new = '/container/set [find where name="trader-sbox"] restart-policy=always'
    unnamed = "/container/set $target restart-policy=always"
    sub_menu = "/container/envs/set [find where list=sbox] start-on-boot=yes"
    assert [rule_container_set(text) for text in (existing, new, unnamed, sub_menu)] == [
        (),
        (("CONTAINER_SET_RESTART_POLICY", 1),),
        (("CONTAINER_SET_RESTART_POLICY", 1),),
        (),
    ]
    every_target = _mutant(rule_container_set, "bool(names & NEW_CONTAINERS) or not names", "True")
    assert every_target(existing) == (("CONTAINER_SET_RESTART_POLICY", 1),)
    unnamed_only = _mutant(rule_container_set, "bool(names & NEW_CONTAINERS) or ", "")
    assert unnamed_only(new) == ()
    any_menu = _mutant(rule_container_set, '!= ("container", "set")', '[:1] != ("container",)')
    assert any_menu(sub_menu) == (("CONTAINER_SET_START_ON_BOOT", 1),)


def test_kit_discovery_and_findings_on_synthetic_trees(tmp_path: Path) -> None:
    absent = tmp_path / "absent"
    absent.mkdir()
    assert discover_kit(absent) == ()
    assert kit_findings(absent) == (("KIT_ABSENT", KIT_RELATIVE, 0),)

    empty = tmp_path / "empty"
    (empty / KIT_RELATIVE).mkdir(parents=True)
    assert discover_kit(empty) == ()
    assert kit_findings(empty) == tuple(
        ("KIT_FILE_MISSING", name, 0) for name in (*KIT_SCRIPTS, KIT_README)
    )

    healthy = tmp_path / "healthy"
    _write_kit(healthy)
    assert [path.name for path in discover_kit(healthy)] == list(KIT_SCRIPTS)
    assert kit_findings(healthy) == ()

    hostile = tmp_path / "hostile"
    _write_kit(
        hostile,
        **{
            "start-trader.rsc": HEALTHY_STOP,
            "watch.rsc": HEALTHY_SCRIPTS + "/export show-sensitive\n",
            KIT_README: HEALTHY_README + f"write to {_DOC_EMAIL}; never use show-sensitive\n",
        },
    )
    (hostile / KIT_RELATIVE / "ups.rsc").unlink()
    assert kit_findings(hostile) == (
        ("KIT_FILE_MISSING", "ups.rsc", 0),
        ("START_ORDER_MISMATCH", "start-trader.rsc", 0),
        ("SHOW_SENSITIVE", "watch.rsc", HEALTHY_SCRIPTS.count("\n") + 1),
        ("EMAIL_ADDRESS", KIT_README, 5),
    )

    def kit_control(function: Callable[[Path], tuple[KitFinding, ...]]) -> bool:
        return (
            function(absent) == (("KIT_ABSENT", KIT_RELATIVE, 0),)
            and function(empty) == kit_findings(empty)
            and function(healthy) == ()
        )

    assert kit_control(kit_findings)
    for old, new in (
        ("if not directory.is_dir():", "if directory.is_dir():"),
        ("if name not in present", "if name in present"),
        ("if not readme.is_file():", "if readme.is_file():"),
    ):
        assert not kit_control(_mutant(kit_findings, old, new))
    without_scripts = _mutant(discover_kit, 'glob("*.rsc")', 'glob("*.md")')
    assert [path.name for path in without_scripts(healthy)] == [KIT_README]
    without_order = _mutant(rules_for, "(rule_start_order,)", "()")
    assert rule_start_order in rules_for("start-trader.rsc")
    assert rule_start_order not in without_order("start-trader.rsc")


def test_repository_kit_is_absent_today_and_is_checked_the_day_it_lands() -> None:
    """Absence is asserted as absence (never as kit acceptance); a landed kit must be clean."""
    directory = ROOT / KIT_RELATIVE
    assert (ROOT / "deploy/router").is_dir()
    findings = kit_findings(ROOT)
    if directory.exists():
        assert findings == ()
    else:
        assert discover_kit(ROOT) == ()
        assert findings == (("KIT_ABSENT", KIT_RELATIVE, 0),)
