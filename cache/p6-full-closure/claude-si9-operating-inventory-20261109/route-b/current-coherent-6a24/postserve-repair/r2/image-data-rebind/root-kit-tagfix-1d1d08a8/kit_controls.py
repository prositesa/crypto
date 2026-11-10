#!/usr/bin/env python3
"""Finite DATA hostile controls for the SI9 Route B kit corrections B2-CLEAN1/2/3.

Recon RECON_ROUTE_B_CLEANUP_REVIEW.json (3d7f90db) and Root's 2026-11-09 22:32 answer require, before Root's
rendered-kit ACK:
  B2-CLEAN1 10-files.rsc removes the run directory only after a complete reference census of EVERY container
            root-dir/layer-dir and EVERY mount src (whole components, leading-slash equivalent), the owned
            identity of the directory, and a recheck before the effect; otherwise it KEEPS/HOLDS it.
  B2-CLEAN2 09-rollback.rsc removes each of the five env rows only when list, key AND the expected value
            match, without printing the value; a changed row is retained and refused.
  B2-CLEAN3 09-rollback.rsc removes each of the 41 mount rows only when list, dst, src AND the expected mode
            match; a mode flip is retained and refused.

Each control RUNS the rendered kit file of this directory through a closed RouterOS-subset interpreter over
RouterOS-print-shaped DATA tables and compares the actual :error word, :put lines and removals with the
expected ones (AGENTS lesson 81: no literal pass). Every control family is shown to turn RED under mutants of
its subject (the design-v2 template text without the correction, and single-guard deletions).

Scope: laptop DATA only. No RouterOS, ssh, Docker or git. The interpreter covers only the constructs these
two files use; RouterOS 7.25 parsing and semantics are NOT measured here (U0 P-ROS9 measures the string
primitives on the router, Root reviews the text). The placeholder fills used for simulation are labelled
ASSUMED and are never written back into the kit. Values of env rows are never printed.

Run: C:/Python314/python.exe -I kit_controls.py      exit 0 only when every control and every mutant row holds.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESIGN = Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\claude-si9-operating-inventory-20261109\\CLAUDE_SI9_ROUTE_B_DESIGN_V2.json')
DESIGN_SHA256 = "3c4372301d85c697b1ba679916eecf4c4557d27b058fef6510df2c1b9766f821"

# Simulation-only fills of U0 placeholders (ASSUMED forms, never written into the kit).
SIM_FILLS = {
    "<<VERIFY:V_STOPPED:$o>>": '([/container/get $o status] = "stopped")',
    "<<VERIFY:V_STOPPED:$c>>": '([/container/get $c status] = "stopped")',
    "<<VERIFY:DIR_TYPE>>": '"directory"',
}


# --- closed RouterOS-subset interpreter -------------------------------------------------------------------


class RosSyntaxError(Exception):
    """Text outside the closed subset (RouterOS would refuse or the subset does not model it)."""


class RosScriptError(Exception):
    """A :error statement: RouterOS aborts the whole imported script."""


class RosRuntimeError(Exception):
    """A runtime failure RouterOS would also abort on (get of no single item, wrong operand type)."""


_OPS = ("&&", "||", "!=", "<=", ">=", "=", "<", ">", "!", ".", "+", "~", "(", ")", "[", "]", "{", "}", ";")
_WORD = re.compile(r"[A-Za-z0-9_:/*\-]+")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUM = re.compile(r"-?[0-9]+")


def tokenize(text: str) -> list[tuple[str, str]]:
    toks: list[tuple[str, str]] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r":
            i += 1
            continue
        if ch == "\n":
            toks.append(("NL", "\n"))
            i += 1
            continue
        if ch == "#":
            if toks and toks[-1] not in (("NL", "\n"), ("OP", ";"), ("OP", "{")):
                raise RosSyntaxError("comment not at a statement start")
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if ch == '"':
            j, buf = i + 1, []
            while True:
                if j >= n or text[j] == "\n":
                    raise RosSyntaxError("unterminated string")
                c = text[j]
                if c == '"':
                    break
                if c == "\\":
                    e = text[j + 1 : j + 2]
                    if e not in ('"', "\\", "$"):
                        raise RosSyntaxError("escape outside the subset")
                    buf.append(e)
                    j += 2
                    continue
                if c == "$":
                    raise RosSyntaxError("string interpolation outside the subset")
                buf.append(c)
                j += 1
            toks.append(("STR", "".join(buf)))
            i = j + 1
            continue
        if ch == "$":
            m = _NAME.match(text, i + 1)
            if not m:
                raise RosSyntaxError("bad variable")
            toks.append(("VAR", m.group(0)))
            i = m.end()
            continue
        for op in _OPS:
            if text.startswith(op, i):
                toks.append(("OP", op))
                i += len(op)
                break
        else:
            m = _WORD.match(text, i)
            if not m:
                raise RosSyntaxError(f"unexpected character {ch!r}")
            toks.append(("WORD", m.group(0)))
            i = m.end()
    toks.append(("EOF", ""))
    return toks


class Parser:
    def __init__(self, toks: list[tuple[str, str]]) -> None:
        self.t, self.i = toks, 0

    def peek(self) -> tuple[str, str]:
        return self.t[self.i]

    def take(self) -> tuple[str, str]:
        tok = self.t[self.i]
        self.i += 1
        return tok

    def expect(self, kind: str, value: str | None = None) -> str:
        tok = self.take()
        if tok[0] != kind or (value is not None and tok[1] != value):
            raise RosSyntaxError(f"expected {kind} {value!r}, got {tok!r}")
        return tok[1]

    def seps(self) -> None:
        while self.peek() in (("NL", "\n"), ("OP", ";")):
            self.i += 1

    def program(self) -> list:
        body = self.body(("EOF", ""))
        self.expect("EOF")
        return body

    def body(self, end: tuple[str, str]) -> list:
        out = []
        self.seps()
        while self.peek() != end:
            if self.peek()[0] == "EOF":
                raise RosSyntaxError("unbalanced block")
            out.append(self.statement())
            if self.peek() not in (("NL", "\n"), ("OP", ";"), end):
                raise RosSyntaxError(f"statement continues with {self.peek()!r}")
            self.seps()
        return out

    def do_block(self, word: str = "do") -> list:
        self.expect("WORD", word)
        self.expect("OP", "=")
        self.expect("OP", "{")
        inner = self.body(("OP", "}"))
        self.expect("OP", "}")
        return inner

    def statement(self) -> tuple:
        kind, value = self.peek()
        if (kind, value) == ("OP", "{"):
            self.take()
            inner = self.body(("OP", "}"))
            self.expect("OP", "}")
            return ("block", inner)
        if kind != "WORD":
            raise RosSyntaxError(f"statement starts with {value!r}")
        self.take()
        if value == ":local":
            name = self.expect("WORD")
            if self.peek() in (("NL", "\n"), ("OP", ";"), ("OP", "}")):
                return ("local", name, None)
            return ("local", name, self.primary())
        if value == ":set":
            return ("set", self.expect("WORD"), self.primary())
        if value == ":if":
            self.expect("OP", "(")
            cond = self.expr()
            self.expect("OP", ")")
            then = self.do_block()
            other = self.do_block("else") if self.peek() == ("WORD", "else") else []
            return ("if", cond, then, other)
        if value == ":foreach":
            name = self.expect("WORD")
            self.expect("WORD", "in")
            self.expect("OP", "=")
            items = self.primary()
            return ("foreach", name, items, self.do_block())
        if value == ":for":
            name = self.expect("WORD")
            self.expect("WORD", "from")
            self.expect("OP", "=")
            lo = self.primary()
            self.expect("WORD", "to")
            self.expect("OP", "=")
            hi = self.primary()
            return ("for", name, lo, hi, self.do_block())
        if value in (":error", ":put"):
            return (value[1:], self.primary())
        if value == ":log":
            self.expect("WORD", "info")
            return ("log", self.primary())
        if value == ":delay":
            seconds = self.expect("WORD")
            if not re.fullmatch(r"[1-9][0-9]*s", seconds):
                raise RosSyntaxError("only a fixed seconds delay is modelled")
            return ("delay", int(seconds[:-1]))
        if value in ("/container/start", "/container/stop"):
            return ("container-act", value.rsplit("/", 1)[1], self.primary(), [])
        if value == "/container/set":
            target, changes = self.primary(), []
            while self.peek() not in (("NL", "\n"), ("OP", ";"), ("OP", "}"), ("EOF", "")):
                field = self.expect("WORD")
                if field not in ("mountlists", "envlists"):
                    raise RosSyntaxError("only original closed scripted set fields are modelled")
                self.expect("OP", "=")
                offered = ("const", self.take()[1]) if self.peek()[0] == "WORD" else self.primary()
                changes.append((field, offered))
            return ("container-act", "set", target, changes)
        if value.startswith("/") and value.endswith("/remove"):
            return ("remove", value[: -len("/remove")], self.primary())
        raise RosSyntaxError(f"statement {value!r} outside the subset")

    def expr(self) -> tuple:
        left = self.and_expr()
        while self.peek() == ("OP", "||"):
            self.take()
            left = ("or", left, self.and_expr())
        return left

    def and_expr(self) -> tuple:
        left = self.cmp_expr()
        while self.peek() == ("OP", "&&"):
            self.take()
            left = ("and", left, self.cmp_expr())
        return left

    def cmp_expr(self) -> tuple:
        left = self.add_expr()
        if self.peek()[0] == "OP" and self.peek()[1] in ("=", "!=", "<", ">", "<=", ">=", "~"):
            op = self.take()[1]
            return ("cmp", op, left, self.add_expr())
        return left

    def add_expr(self) -> tuple:
        left = self.unary()
        while self.peek() in (("OP", "."), ("OP", "+"), ("WORD", "-")):
            op = self.take()[1]
            left = ("arith", op, left, self.unary())
        return left

    def unary(self) -> tuple:
        if self.peek() == ("OP", "!"):
            self.take()
            return ("not", self.unary())
        return self.primary()

    def primary(self) -> tuple:
        kind, value = self.take()
        if kind == "STR":
            return ("const", value)
        if kind == "VAR":
            return ("var", value)
        if kind == "WORD":
            if _NUM.fullmatch(value):
                return ("const", int(value))
            if value in ("true", "false"):
                return ("const", value == "true")
            raise RosSyntaxError(f"bare word {value!r} in an expression")
        if (kind, value) == ("OP", "("):
            inner = self.expr()
            self.expect("OP", ")")
            return inner
        if (kind, value) == ("OP", "["):
            command = self.command()
            self.expect("OP", "]")
            return command
        if (kind, value) == ("OP", "{"):
            items = []
            while self.peek() != ("OP", "}"):
                items.append(self.primary())
                if self.peek() == ("OP", ";"):
                    self.take()
            self.expect("OP", "}")
            return ("array", items)
        raise RosSyntaxError(f"unexpected {value!r}")

    def command(self) -> tuple:
        name = self.expect("WORD")
        if name in (":len", ":typeof", ":tostr"):
            return ("call", name, [self.primary()])
        if name == ":pick":
            return ("call", name, [self.primary(), self.primary(), self.primary()])
        if name == ":find":
            args = [self.primary(), self.primary()]
            if self.peek() != ("OP", "]"):
                args.append(self.primary())
            return ("call", name, args)
        if name.startswith("/") and name.endswith("/find"):
            cond = None
            if self.peek() == ("WORD", "where"):
                self.take()
                cond = self.cond()
            return ("find", name[: -len("/find")], cond)
        if name.startswith("/") and name.endswith("/get"):
            if name == "/container/config/get":
                return ("config-get", self.expect("WORD"))
            target = self.primary()
            return ("get", name[: -len("/get")], target, self.expect("WORD"))
        raise RosSyntaxError(f"command {name!r} outside the subset")

    def cond(self) -> tuple:
        left = self.cond_and()
        while self.peek() == ("WORD", "or"):
            self.take()
            left = ("or", left, self.cond_and())
        return left

    def cond_and(self) -> tuple:
        left = self.cond_atom()
        while self.peek() == ("WORD", "and"):
            self.take()
            left = ("and", left, self.cond_atom())
        return left

    def cond_atom(self) -> tuple:
        if self.peek() == ("OP", "("):
            self.take()
            inner = self.cond()
            self.expect("OP", ")")
            return inner
        prop = self.expect("WORD")
        op = self.expect("OP")
        if op not in ("=", "!=", "~"):
            raise RosSyntaxError(f"where operator {op!r}")
        return ("prop", prop, op, self.primary())


def _str(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ";".join(_str(v) for v in value)
    return str(value)


def _eq(a: object, b: object) -> bool:
    return type(a) is type(b) and a == b


class FirstEffectReached(Exception):
    """Intentional prefix-only DATA-model stop after recording the real parsed act."""


class Ros:
    """RouterOS menus as ordered row tables; ids are '*<n>' strings, find returns a list of ids."""

    def __init__(self, tables: dict[str, list[dict]], hooks=(), first_effect_only=False) -> None:
        self.tables = copy.deepcopy(tables)
        self.hooks = list(hooks)
        self.puts: list[str] = []
        self.removed: list[tuple[str, dict]] = []
        self.logs: list[str] = []
        self.effects: list[tuple] = []
        self.gets: list[tuple] = []
        self.first_effect_only = first_effect_only

    def rows(self, menu: str) -> list[dict]:
        if menu not in self.tables:
            raise RosRuntimeError(f"menu {menu} not modelled")
        return self.tables[menu]

    def one(self, menu: str, target: object) -> dict:
        ids = target if isinstance(target, list) else [target]
        if len(ids) != 1:
            raise RosRuntimeError(f"{menu} get needs exactly one item, got {len(ids)}")
        for row in self.rows(menu):
            if row[".id"] == ids[0]:
                return row
        raise RosRuntimeError(f"{menu} no such item")

    def match(self, cond: tuple | None, row: dict, scope: list[dict]) -> bool:
        if cond is None:
            return True
        if cond[0] == "or":
            return self.match(cond[1], row, scope) or self.match(cond[2], row, scope)
        if cond[0] == "and":
            return self.match(cond[1], row, scope) and self.match(cond[2], row, scope)
        _, prop, op, value_node = cond
        have, want = row.get(prop), self.eval(value_node, scope)
        if op == "~":
            return have is not None and re.search(_str(want), _str(have)) is not None
        same = have is not None and _eq(have, want)
        return same if op == "=" else not same

    def lookup(self, scope: list[dict], name: str) -> dict:
        for frame in reversed(scope):
            if name in frame:
                return frame
        raise RosSyntaxError(f"unknown variable {name}")

    def eval(self, node: tuple, scope: list[dict]) -> object:  # noqa: C901, PLR0911, PLR0912
        tag = node[0]
        if tag == "const":
            return node[1]
        if tag == "var":
            return self.lookup(scope, node[1])[node[1]]
        if tag == "array":
            return [self.eval(item, scope) for item in node[1]]
        if tag == "not":
            value = self.eval(node[1], scope)
            if not isinstance(value, bool):
                raise RosRuntimeError("! needs a boolean")
            return not value
        if tag in ("or", "and"):
            left = self.eval(node[1], scope)
            if not isinstance(left, bool):
                raise RosRuntimeError(f"{tag} needs booleans")
            if (tag == "or" and left) or (tag == "and" and not left):
                return left
            right = self.eval(node[2], scope)
            if not isinstance(right, bool):
                raise RosRuntimeError(f"{tag} needs booleans")
            return right
        if tag == "cmp":
            _, op, a_node, b_node = node
            a, b = self.eval(a_node, scope), self.eval(b_node, scope)
            if op == "=":
                return _eq(a, b)
            if op == "!=":
                return not _eq(a, b)
            if op == "~":
                return re.search(_str(b), _str(a)) is not None
            if not (type(a) is int and type(b) is int):
                raise RosRuntimeError("ordering needs numbers")
            return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
        if tag == "arith":
            _, op, a_node, b_node = node
            a, b = self.eval(a_node, scope), self.eval(b_node, scope)
            if op == ".":
                return _str(a) + _str(b)
            if not (type(a) is int and type(b) is int):
                raise RosRuntimeError(f"{op} needs numbers")
            return a + b if op == "+" else a - b
        if tag == "call":
            return self.call(node[1], [self.eval(arg, scope) for arg in node[2]])
        if tag == "find":
            return [row[".id"] for row in self.rows(node[1]) if self.match(node[2], row, scope)]
        if tag == "get":
            target = self.eval(node[2], scope)
            self.gets.append((node[1], copy.deepcopy(target), node[3]))
            return self.one(node[1], target).get(node[3])
        if tag == "config-get":
            config = self.rows("/container/config")
            if len(config) != 1:
                raise RosRuntimeError("config must be exactly one row")
            return config[0].get(node[1])
        raise RosSyntaxError(f"node {tag}")

    @staticmethod
    def call(name: str, args: list[object]) -> object:  # noqa: PLR0911
        if name == ":len":
            value = args[0]
            return 0 if value is None else len(value) if isinstance(value, (str, list)) else len(_str(value))
        if name == ":tostr":
            return _str(args[0])
        if name == ":typeof":
            value = args[0]
            if value is None:
                return "nil"
            return {bool: "bool", int: "num", str: "str", list: "array"}[type(value)]
        if name == ":pick":
            value, start, end = args
            if not (type(start) is int and type(end) is int):
                raise RosRuntimeError(":pick needs numbers")
            return _str(value)[max(start, 0) : max(end, 0)]
        if name == ":find":
            haystack, needle = _str(args[0]), _str(args[1])
            start = args[2] if len(args) == 3 else 0
            if type(start) is not int:
                raise RosRuntimeError(":find start needs a number")
            # Modelled RouterOS behaviour: the search begins AFTER the start position (hence -1 for 0);
            # U0 P-ROS9 measures it on the router.
            index = haystack.find(needle, start + 1)
            return None if index < 0 else index
        raise RosSyntaxError(name)

    def run_body(self, body: list, scope: list[dict]) -> None:
        for statement in body:
            self.run(statement, scope)

    def run(self, st: tuple, scope: list[dict]) -> None:  # noqa: C901, PLR0912
        tag = st[0]
        if tag == "block":
            self.run_body(st[1], [*scope, {}])
        elif tag == "local":
            scope[-1][st[1]] = None if st[2] is None else self.eval(st[2], scope)
        elif tag == "set":
            self.lookup(scope, st[1])[st[1]] = self.eval(st[2], scope)
        elif tag == "if":
            cond = self.eval(st[1], scope)
            if not isinstance(cond, bool):
                raise RosRuntimeError(":if needs a boolean")
            self.run_body(st[2] if cond else st[3], [*scope, {}])
        elif tag == "foreach":
            items = self.eval(st[2], scope)
            for item in items if isinstance(items, list) else [items]:
                self.run_body(st[3], [*scope, {st[1]: item}])
        elif tag == "for":
            lo, hi = self.eval(st[2], scope), self.eval(st[3], scope)
            if not (type(lo) is int and type(hi) is int):
                raise RosRuntimeError(":for needs numbers")
            for value in range(lo, hi + 1):
                self.run_body(st[4], [*scope, {st[1]: value}])
        elif tag == "error":
            raise RosScriptError(_str(self.eval(st[1], scope)))
        elif tag == "put":
            line = _str(self.eval(st[1], scope))
            self.puts.append(line)
            for prefix, hook in self.hooks:
                if line.startswith(prefix):
                    hook(self.tables)
        elif tag == "log":
            self.logs.append(_str(self.eval(st[1], scope)))
        elif tag == "delay":
            # DATA tick only: never sleeps or runs RouterOS. Hooks model deferred deletion.
            for prefix, hook in self.hooks:
                if prefix == "DELAY":
                    hook(self.tables)
        elif tag == "container-act":
            row = self.one("/container", self.eval(st[2], scope))
            changes = {name: self.eval(value, scope) for name, value in st[3]}
            self.effects.append((st[1], row[".id"], copy.deepcopy(changes)))
            if st[1] == "set":
                row.update(changes)
            else:
                row["status"] = "running" if st[1] == "start" else "stopped"
            if self.first_effect_only:
                raise FirstEffectReached
        elif tag == "remove":
            target = self.eval(st[2], scope)
            for one_id in target if isinstance(target, list) else [target]:
                row = self.one(st[1], one_id)
                self.rows(st[1]).remove(row)
                self.removed.append((st[1], row))
                self.effects.append(("remove", st[1], row[".id"]))
                for prefix, hook in self.hooks:
                    if prefix == "REMOVED":
                        hook(self.tables)
        else:
            raise RosSyntaxError(tag)


def execute(text: str, tables: dict[str, list[dict]], hooks=(), *, first_effect_only=False) -> dict:
    """Run one rendered file (placeholders filled for simulation only) and return what actually happened."""
    if first_effect_only:
        lines = text.splitlines(keepends=True)
        last = next(i for i, line in enumerate(lines) if not line.lstrip().startswith("#") and re.search(r"/container/(?:set|start|stop) ", line))
        text = "".join(lines[:last + 1])
        # Close only the lexical block scopes around this real original act. Later code is not qualified here.
        depth = text.count("{") - text.count("}")
        if depth < 0:
            raise RosSyntaxError("invalid first-act prefix")
        text += "\n" + "}\n" * depth
    for placeholder, fill in SIM_FILLS.items():
        text = text.replace(placeholder, fill)
    ros = Ros(tables, hooks, first_effect_only)
    error, prefix_reached = None, False
    try:
        if "<<VERIFY:" in text:
            raise RosSyntaxError("unfilled VERIFY placeholder")
        ros.run_body(Parser(tokenize(text)).program(), [{}])
    except FirstEffectReached:
        prefix_reached = True
    except RosScriptError as exc:
        error = str(exc)
    except (RosSyntaxError, RosRuntimeError) as exc:
        error = f"INTERPRETER {type(exc).__name__}: {exc}"
    return {"error": error, "puts": ros.puts, "removed": ros.removed, "tables": ros.tables, "effects": ros.effects, "gets": ros.gets, "scope": "PREFIX_FIRST_EFFECT" if first_effect_only else "WHOLE_MODELLED_SCRIPT", "prefix_reached": prefix_reached}


# --- RouterOS-print-shaped DATA ---------------------------------------------------------------------------

_PAIR = re.compile(r'([A-Za-z][A-Za-z0-9-]*)=("(?:[^"\\]|\\.)*"|\S+)')


def parse_print(text: str) -> list[dict]:
    """Rows of a '/menu/print detail' listing: ' N  key=value key="value" ...' (one row per line)."""
    rows = []
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\s+(.*)$", line)
        if not m:
            continue
        row: dict[str, object] = {}
        for key, raw in _PAIR.findall(m.group(2)):
            value = raw[1:-1].replace('\\"', '"').replace("\\\\", "\\") if raw.startswith('"') else raw
            row[key] = int(value) if key == "size" and value.isdigit() else value
        rows.append(row)
    return rows


def print_rows(rows: list[dict]) -> str:
    out = []
    for index, row in enumerate(rows):
        pairs = []
        for key, value in row.items():
            pairs.append(f"{key}={value}" if isinstance(value, int) else f'{key}="{value}"')
        out.append(f" {index:<3} " + " ".join(pairs))
    return "\n".join(out) + "\n"


FOREIGN_CONTAINERS = """\
 0   name="trader-vps" root-dir="nvme1/vps/root" layer-dir="nvme1/containers" mountlists="vps" status="running"
 1   name="trader-test" root-dir="nvme1/test/root2" layer-dir="nvme1/test/layers2" mountlists="test" status="running" tag="original-test-image"
 2   name="trader-test2" root-dir="/nvme1/test2/root" layer-dir="/nvme1/test2/layers" mountlists="test2" status="running"
 3   name="trader-test3" root-dir="/nvme1/test3/root" layer-dir="/nvme1/test3/layers" mountlists="test3" status="running"
"""
FOREIGN_MOUNTS = """\
 0   list="vps" src="nvme1/vps/home" dst="/home/trader" mode="rw"
 1   list="vps" src="nvme1/vps/data" dst="/data" mode="rw"
 2   list="vps" src="nvme1/vps/sshkeys" dst="/etc/ssh/keys" mode="rw"
 3   list="test" src="nvme1/test/home" dst="/home/trader" mode="rw"
 4   list="test" src="nvme1/test/data" dst="/data" mode="rw"
 5   list="test" src="nvme1/test/sshkeys" dst="/etc/ssh/keys" mode="rw"
 6   list="test2" src="/nvme1/test2/data" dst="/data" mode="rw"
 7   list="test3" src="/nvme1/test3/data" dst="/data" mode="rw"
"""
FOREIGN_ENVS = """\
 0   list="test" key="AUTHORIZED_KEY" value="ssh-ed25519 SYNTHETIC-PUBLIC-TEST-KEY"
 1   list="test2" key="HOSTNAME" value="trader-test2"
"""
FOREIGN_VETHS = """\
 0   name="veth-vps" address="172.31.0.2/24" gateway="172.31.0.1" comment=""
 1   name="veth-test" address="172.31.0.3/24" gateway="172.31.0.1" comment=""
"""


def owned_rows(setup: str) -> dict[str, list[dict]]:
    """The rows 01-setup.rsc creates, read from its own add lines (the env values stay in memory only)."""
    mounts = [
        {"list": m[0], "src": m[1], "dst": m[2], "mode": m[3]}
        for m in re.findall(
            r"^/container/mounts/add list=(\S+) src=(\S+) dst=(\S+) mode=(\S+)$", setup, re.M
        )
    ]
    envs = [
        {"list": m[0], "key": m[1], "value": m[2] or m[3]}
        for m in re.findall(r'^/container/envs/add list=(\S+) key=(\S+) value=(?:"([^"]*)"|(\S+))$', setup, re.M)
    ]
    veths = [
        {"name": m[0], "address": m[1], "gateway": m[2], "comment": m[3]}
        for m in re.findall(
            r'^/interface/veth/add name=(\S+) address=(\S+) gateway=(\S+) comment="([^"]*)"$', setup, re.M
        )
    ]
    containers = [
        {"interface": m[0], "envlists": m[1] or "", "mountlists": m[2], "root-dir": m[3],
         "layer-dir": m[4], "name": m[5], "status": "stopped", "tag": "SIM-original-image:" + m[5]}
        for m in re.findall(
            r"^/container/add file=\S+ interface=(\S+) (?:envlists=(\S+) )?mountlists=(\S+) root-dir=(\S+)"
            r" layer-dir=(\S+) name=(\S+) ", setup, re.M)
    ]
    return {"mounts": mounts, "envs": envs, "veths": veths, "containers": containers}


def with_ids(tables: dict[str, list[dict]]) -> dict[str, list[dict]]:
    serial = 0
    for rows in tables.values():
        for row in rows:
            serial += 1
            row[".id"] = f"*{serial:x}"
    return tables


def state_before_09(owned: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """trader-test/vps/2/3 rows plus every row 01-setup created, the four role containers stopped. Every
    third owned mount src and container root-dir is shown with a leading '/' (the measured P0 D3 form)."""
    mounts = [dict(r) for r in owned["mounts"]]
    for index, row in enumerate(mounts):
        if index % 3 == 1:
            row["src"] = "/" + str(row["src"])
    containers = [dict(r) for r in owned["containers"]]
    containers[1]["root-dir"] = "/" + str(containers[1]["root-dir"])
    tables = {
        "/container": parse_print(FOREIGN_CONTAINERS) + parse_print(print_rows(containers)),
        "/container/mounts": parse_print(FOREIGN_MOUNTS) + parse_print(print_rows(mounts)),
        "/container/envs": parse_print(FOREIGN_ENVS) + parse_print(print_rows(owned["envs"])),
        "/container/config": [{"layer-dir": "nvme1/containers", "tmpdir": "nvme1/tmp"}],
        "/interface/veth": parse_print(FOREIGN_VETHS) + parse_print(print_rows(owned["veths"])),
        "/file": [],
    }
    return with_ids(tables)


def files_print(r8: str, size: int) -> str:
    run = f"nvme1/test/data/si9b-{r8}"
    return f"""\
 0   name="nvme1/trader-vps-si9b-{r8}-arm64.tar" type="file" size={size}
 1   name="{run}" type="directory" size=0
 2   name="{run}/ws" type="directory" size=0
 3   name="{run}/wsx" type="directory" size=0
 4   name="{run}/sbox" type="directory" size=0
 5   name="{run}/probe" type="directory" size=0
 6   name="{run}/layers" type="directory" size=0
 7   name="{run}/ws/bin" type="directory" size=0
 8   name="{run}/layers/blob-0001" type="file" size=4096
 9   name="{run}x" type="directory" size=0
10   name="nvme1/test/data" type="directory" size=0
11   name="nvme1/test/data/si9b-xfer/trader-vps-si9b-arm64.tar" type="file" size={size}
12   name="nvme1/trader-test-0.1.3-arm64.tar" type="file" size=123456789
"""


def state_before_10(after_09: dict[str, list[dict]], r8: str, size: int) -> dict[str, list[dict]]:
    tables = copy.deepcopy(after_09)
    serial = 1 + max(int(row[".id"][1:], 16) for rows in tables.values() for row in rows)
    for row in parse_print(files_print(r8, size)):
        row[".id"] = f"*{serial:x}"
        serial += 1
        tables["/file"].append(row)
    return tables


# --- controls ---------------------------------------------------------------------------------------------


class Kit:
    def __init__(self) -> None:
        self.kit = json.loads((HERE / "KIT.json").read_text(encoding="utf-8"))
        self.r8 = str(self.kit["run"])
        self.size = int(self.kit["image_bytes"])
        self.text = {name: (HERE / name).read_bytes().decode("utf-8") for name in self.kit["files"]}
        self.owned = owned_rows(self.text["01-setup.rsc"])
        self.run_dir = f"nvme1/test/data/si9b-{self.r8}"
        self.old_run_dir = f"nvme1/test/si9b-{self.r8}"
        # One original U0/U1 DATA binding, captured before hostile mutations, never from a mutated candidate.
        original_config = state_before_09(self.owned)
        self.original_config_ids = {}
        for menu, token, props in (
            ("/container", "OWN_CONTAINER_ID", ("name",)),
            ("/container/mounts", "OWN_MOUNT_ID", ("list", "dst")),
            ("/container/envs", "OWN_ENV_ID", ("list", "key")),
            ("/interface/veth", "OWN_VETH_ID", ("name",)),
        ):
            for row in original_config[menu]:
                if not any("si9b-" in str(row.get(prop)) for prop in props):
                    continue
                arg = ",".join(str(row[prop]) for prop in props)
                placeholder = "<<VERIFY:" + token + ":" + arg + ">>"
                self.original_config_ids[(menu, arg)] = row[".id"]
                SIM_FILLS[placeholder] = json.dumps(row[".id"])
        assert len(self.original_config_ids) == 54
        for row in original_config["/container"]:
            if not str(row["name"]).startswith("trader-si9b-"):
                continue
            for field, token in (("root-dir", "OWN_ROOT"), ("layer-dir", "OWN_LAYER"),
                                 ("interface", "OWN_INTERFACE"), ("tag", "OWN_IMAGE"),
                                 ("envlists", "OWN_INITIAL_ENVLIST")):
                SIM_FILLS["<<VERIFY:" + token + ":" + row["name"] + ">>"] = json.dumps(row[field])
        SIM_FILLS["<<VERIFY:OWN_IMAGE_GET:$issuedRole>>"] = "/container/get $issuedRole tag"
        config = original_config["/container/config"][0]
        SIM_FILLS["<<VERIFY:OWN_CONFIG_LAYER>>"] = json.dumps(config["layer-dir"])
        SIM_FILLS["<<VERIFY:OWN_CONFIG_TMP>>"] = json.dumps(config["tmpdir"])
        original09 = execute(self.text["09-rollback.rsc"], original_config)
        baseline = state_before_10(original09["tables"], self.r8, self.size)
        carrier = next(row for row in baseline["/container"] if row["name"] == "trader-test")
        mount = next(row for row in baseline["/container/mounts"] if row["list"] == "test" and row["dst"] == "/data")
        run = next(row for row in baseline["/file"] if row["name"] == self.run_dir)
        bindings = {"CARRIER_CONTAINER_ID": carrier[".id"], "CARRIER_ROOT": carrier["root-dir"],
                    "CARRIER_LISTS": carrier["mountlists"], "CARRIER_IMAGE": carrier["tag"],
                    "CARRIER_LIST": mount["list"], "CARRIER_MOUNT_ID": mount[".id"],
                    "CARRIER_SRC": mount["src"], "CARRIER_MODE": mount["mode"], "RUN_DIR_ID": run[".id"]}
        for key, value in bindings.items():
            SIM_FILLS["<<VERIFY:" + key + ">>"] = json.dumps(value)
        SIM_FILLS["<<VERIFY:CARRIER_IMAGE_GET:$carrier>>"] = "/container/get $carrier tag"

        if [len(self.owned[k]) for k in ("mounts", "envs", "veths", "containers")] != [41, 5, 4, 4]:
            raise SystemExit("01-setup.rsc does not create 41 mounts, 5 envs, 4 veths and 4 containers")
        # The public test values of the two TRADER_VAULT_KEY rows (KAT tvk1 text, workshop placeholder), read from
        # 01-setup.rsc and kept in memory only; nothing here prints them.
        self.secret_by_list = {str(r["list"]): str(r["value"]) for r in self.owned["envs"] if r["key"] == "TRADER_VAULT_KEY"}
        self.secrets = list(self.secret_by_list.values())
        if sorted(self.secret_by_list) != ["si9b-sbox", "si9b-wsk"]:
            raise SystemExit("01-setup.rsc does not hold exactly the two TRADER_VAULT_KEY rows")


def present(tables: dict[str, list[dict]], menu: str, **fields: object) -> bool:
    return any(all(row.get(k) == v for k, v in fields.items()) for row in tables[menu])


def file_present(tables: dict[str, list[dict]], name: str) -> bool:
    """A /file row named ``name`` in either measured form (with or without the leading '/')."""
    return any(row.get("name") in (name, "/" + name) for row in tables["/file"])


run_dir_present = file_present


def check_09_healthy(kit: Kit, result: dict) -> tuple[bool, str]:
    kinds = sorted({menu for menu, _ in result["removed"]})
    counts = {menu: sum(1 for m, _ in result["removed"] if m == menu) for menu in kinds}
    foreign = all(
        present(result["tables"], "/container", name=n) for n in ("trader-vps", "trader-test", "trader-test2")
    ) and present(result["tables"], "/container/mounts", list="test", dst="/data")
    want = {"/container": 4, "/container/envs": 5, "/container/mounts": 41, "/interface/veth": 4}
    ok = (
        result["error"] is None
        and result["puts"][-1:] == [f"SI9B_OWN_CONFIG_REMOVED run {kit.r8}"]
        and counts == want
        and foreign
    )
    return ok, f"error={result['error']} removed={counts} foreign_kept={foreign}"


def control_rows_09(kit: Kit, text: str) -> list[tuple[str, str, bool, str]]:
    """(family, name, ok, detail) of every 09-rollback control on ``text``."""
    base = state_before_09(kit.owned)
    rows = []
    healthy = execute(text, base)
    ok, detail = check_09_healthy(kit, healthy)
    rows.append(("B2-CLEAN2/3", "healthy exact rows (incl. leading-slash src) are all removed", ok, detail))
    owned_mounts = [r for r in base["/container/mounts"] if str(r["list"]).startswith("si9b-")]
    for row in owned_mounts:
        flipped = "ro" if row["mode"] == "rw" else "rw"
        state = copy.deepcopy(base)
        target = next(r for r in state["/container/mounts"] if r[".id"] == row[".id"])
        target["mode"] = flipped
        result = execute(text, state)
        want = f"SI9B_FOREIGN_MOUNT_MODE {row['list']} {row['dst']}"
        kept = present(result["tables"], "/container/mounts", **{".id": row[".id"], "mode": flipped})
        ok = result["error"] == want and kept and not any("OWN_CONFIG_REMOVED" in p for p in result["puts"])
        name = f"mode flip {row['mode']}->{flipped} {row['list']} {row['dst']} is retained and refused"
        rows.append(("B2-CLEAN3", name, ok, f"error={result['error']} kept={kept}"))
    for label, change in (("mode missing", lambda r: r.pop("mode")), ("src changed", None)):
        state = copy.deepcopy(base)
        target = next(r for r in state["/container/mounts"] if r["list"] == "si9b-sb" and r["dst"] == "/data/si-out")
        if change is None:
            target["src"] = "nvme1/test/data/si9b/sb"
            want = "SI9B_FOREIGN_MOUNT si9b-sb /data/si-out"
        else:
            change(target)
            want = "SI9B_FOREIGN_MOUNT_MODE si9b-sb /data/si-out"
        result = execute(text, state)
        kept = present(result["tables"], "/container/mounts", **{".id": target[".id"]})
        rows.append(("B2-CLEAN3", f"{label} si9b-sb /data/si-out is retained and refused",
                     result["error"] == want and kept, f"error={result['error']} kept={kept}"))
    for index, row in enumerate(r for r in base["/container/envs"] if str(r["list"]).startswith("si9b-")):
        for label, new_value in (("value changed", f"CHANGED-NOT-THE-CREATED-VALUE-{index}"), ("value missing", None)):
            state = copy.deepcopy(base)
            target = next(r for r in state["/container/envs"] if r[".id"] == row[".id"])
            if new_value is None:
                target.pop("value")
            else:
                target["value"] = new_value
            result = execute(text, state)
            want = f"SI9B_FOREIGN_ENV {row['list']} {row['key']}"
            kept = present(result["tables"], "/container/envs", **{".id": row[".id"]})
            printed = "\n".join([*result["puts"], str(result["error"])])
            leaked = any(s and s in printed for s in [new_value, *kit.secrets])
            ok = result["error"] == want and kept and not leaked
            rows.append(("B2-CLEAN2", f"{label} {row['list']} {row['key']} is retained, refused, value not printed",
                         ok, f"error={result['error']} kept={kept} value_printed={leaked}"))
    state = copy.deepcopy(base)
    state["/container"].append({".id": "*ef00", "name": "foreign-env-consumer", "root-dir": "nvme1/foreign", "envlists": "si9b-sbox", "status": "running"})
    result = execute(text, state)
    kept = present(result["tables"], "/container/envs", list="si9b-sbox", key="ROLE")
    rows.append(("ENV-REF", "foreign container still referencing own envlist retains env rows", result["error"] == "SI9B_ENV_STILL_REFERENCED" and kept, f"error={result['error']} kept={kept}"))
    return rows


def control_rows_10(kit: Kit, text: str, text_09: str) -> list[tuple[str, str, bool, str]]:
    """(family, name, ok, detail) of every 10-files control on ``text``; the DATA starts from the actual
    state the rendered 09-rollback.rsc leaves on the healthy DATA."""
    after_09 = execute(text_09, state_before_09(kit.owned))["tables"]
    base = state_before_10(after_09, kit.r8, kit.size)
    run_dir, done = kit.run_dir, f"SI9B_FILES_REMOVED run {kit.r8}: "
    tar = f"nvme1/trader-vps-si9b-{kit.r8}-arm64.tar"
    rows = []

    def add_container(state: dict, **fields: object) -> None:
        state["/container"].append({".id": "*f00", "status": "running", "mountlists": "other", **fields})

    def add_mount(state: dict, src: str) -> None:
        state["/container/mounts"].append({".id": "*f01", "list": "other", "src": src, "dst": "/x", "mode": "rw"})

    def removed(result: dict) -> tuple[bool, str]:
        gone = not file_present(result["tables"], run_dir) and not file_present(result["tables"], tar)
        ok = result["error"] is None and bool(result["puts"]) and result["puts"][-1].startswith(done) and gone
        siblings = file_present(result["tables"], run_dir + "x") and file_present(
            result["tables"], "nvme1/test/data/si9b-xfer/trader-vps-si9b-arm64.tar"
        )
        return ok and siblings, f"error={result['error']} run_dir_gone={gone} siblings_kept={siblings}"

    def held(word: str) -> object:
        def check(result: dict) -> tuple[bool, str]:
            kept = run_dir_present(result["tables"], run_dir)
            ok = result["error"] == word and kept and not any(p.startswith(done) for p in result["puts"])
            return ok, f"error={result['error']} run_dir_kept={kept}"
        return check

    def slash_everywhere(state: dict) -> None:
        for row in state["/file"]:
            row["name"] = "/" + str(row["name"])
        for row in state["/container"]:
            if row["name"] != "trader-test":
                row["root-dir"] = "/" + str(row["root-dir"]).lstrip("/")

    def replace_dir(state: dict) -> None:
        for row in state["/file"]:
            if row["name"] == run_dir:
                row[".id"] = "*fff"

    def reference_appears(state: dict) -> None:
        add_container(state, name="late-ct", **{"root-dir": run_dir + "/ws", "layer-dir": "nvme1/late/l"})

    referenced = "SI9B_RUN_DIR_REFERENCED_HELD"
    cases = [
        ("healthy: tar and run dir removed, siblings and foreign files kept", lambda s: None, (), removed),
        ("healthy leading-slash paths with exact original carrier unchanged", slash_everywhere, (), removed),
        ("prefix-confusable sibling root-dir/src (si9b-R8x, si9b-R80) is NOT a reference",
         lambda s: (add_container(s, name="sib-ct", **{"root-dir": run_dir + "x/root", "layer-dir": "nvme1/sib/l"}),
                    add_mount(s, "/" + run_dir + "0")), (), removed),
        ("foreign non-si9b container root-dir EQUAL to the run dir",
         lambda s: add_container(s, name="other-ct", **{"root-dir": run_dir, "layer-dir": "nvme1/o/l"}), (),
         held(referenced)),
        ("foreign container root-dir UNDER the run tree (leading slash)",
         lambda s: add_container(s, name="other-ct", **{"root-dir": "/" + run_dir + "/ws", "layer-dir": "nvme1/o/l"}),
         (), held(referenced)),
        ("foreign container layer-dir = the run tree's layers",
         lambda s: add_container(s, name="other-ct", **{"root-dir": "nvme1/o/r", "layer-dir": run_dir + "/layers"}),
         (), held(referenced)),
        ("foreign mount src under the run tree", lambda s: add_mount(s, run_dir + "/layers/x"), (), held(referenced)),
        ("foreign container root-dir ABOVE the run dir (nvme1/test)",
         lambda s: add_container(s, name="other-ct", **{"root-dir": "nvme1/test", "layer-dir": "nvme1/o/l"}), (),
         held(referenced)),
        ("foreign mount src ABOVE the run dir (/nvme1)", lambda s: add_mount(s, "/nvme1"), (), held(referenced)),
        ("non-canonical double slash path naming the run tree",
         lambda s: add_container(s, name="other-ct", **{"root-dir": "nvme1//test/si9b-" + kit.r8, "layer-dir": "nvme1/o/l"}),
         (), held(referenced)),
        ("non-canonical dot component naming the run tree", lambda s: add_mount(s, "nvme1/test/./si9b-" + kit.r8), (),
         held(referenced)),
        ("empty layer-dir of a foreign container is an unknown reference",
         lambda s: add_container(s, name="other-ct", **{"root-dir": "nvme1/o/r", "layer-dir": ""}), (),
         held(referenced)),
        ("foreign entry inside the run dir",
         lambda s: s["/file"].append({".id": "*f02", "name": run_dir + "/other", "type": "directory", "size": 0}),
         (), held("SI9B_RUN_DIR_FOREIGN_ENTRY_HELD")),
        ("object at the run-dir name is not a directory",
         lambda s: next(r for r in s["/file"] if r["name"] == run_dir).update(type="file"), (),
         held("SI9B_RUN_DIR_NOT_DIRECTORY_HELD")),
        ("two run-dir entries (both slash forms)",
         lambda s: s["/file"].append({".id": "*f03", "name": "/" + run_dir, "type": "directory", "size": 0}), (),
         held("SI9B_RUN_DIR_NOT_UNIQUE_HELD")),
        ("run dir replaced between the two census passes", lambda s: None,
         (("SI9B-RUNDIR-CENSUS pass 1", replace_dir),), held("SI9B_RUN_DIR_CHANGED_HELD")),
        ("a reference appears between the two census passes (recheck before the effect)", lambda s: None,
         (("SI9B-RUNDIR-CENSUS pass 1", reference_appears),), held(referenced)),
    ]
    for name, mutate, hooks, check in cases:
        state = copy.deepcopy(base)
        mutate(state)
        ok, detail = check(execute(text, state, hooks))
        rows.append(("B2-CLEAN1", name, ok, detail))
    for name, mutate, word in (
        ("a trader-si9b container still present: nothing removed",
         lambda s: add_container(s, name="trader-si9b-ws", **{"root-dir": run_dir + "/ws", "layer-dir": run_dir + "/layers"}),
         "SI9B_CONTAINERS_STILL_PRESENT"),
        ("tar of another size: tar and run dir kept",
         lambda s: next(r for r in s["/file"] if r["name"] == tar).update(size=kit.size + 1), "SI9B_FOREIGN_TAR"),
    ):
        state = copy.deepcopy(base)
        mutate(state)
        result = execute(text, state)
        kept = file_present(result["tables"], run_dir) and file_present(result["tables"], tar)
        rows.append(("B2-CLEAN1", name, result["error"] == word and kept, f"error={result['error']} kept={kept}"))
    def move_owned_child(tables):
        old = run_dir + "/layers"
        for row in tables["/file"]:
            if row["name"] == old or row["name"].startswith(old + "/"):
                row["name"] = run_dir + "/wsx/moved-layers" + row["name"][len(old):]
    changed = execute(text, base, (("SI9B-RUNDIR-CENSUS pass 1", move_owned_child),))
    rows.append(("B2-CLEAN1", "owned child set changes between passes while original run-dir ID stays", changed["error"] == "SI9B_RUN_DIR_CHANGED_HELD" and run_dir_present(changed["tables"], run_dir), f"error={changed['error']}"))
    return rows


def control_rows_original_ids(kit: Kit, text: str) -> list[tuple]:
    base = state_before_09(kit.owned)
    rows = []
    healthy = execute(text, base)
    ok, detail = check_09_healthy(kit, healthy)
    rows.append(("U1-IDS", "healthy original54 rows physically removed in DATA model", ok, detail))
    selected = [
        ("/container", lambda row: row.get("name") == "trader-si9b-ws"),
        ("/container", lambda row: row.get("name") == "trader-si9b-probe"),
        ("/container/mounts", lambda row: row.get("list") == "si9b-sb" and row.get("dst") == "/mnt/si9b-tool"),
        ("/container/envs", lambda row: row.get("list") == "si9b-sbox" and row.get("key") == "TRADER_VAULT_KEY"),
        ("/interface/veth", lambda row: row.get("name") == "veth-si9b-probe"),
    ]
    for menu, choose in selected:
        offered = copy.deepcopy(base)
        row = next(row for row in offered[menu] if choose(row))
        original_id = row[".id"]
        row[".id"] = "*foreign-u1-replacement"
        got = execute(text, offered)
        ok = got["error"] is not None and got["error"].startswith("SI9B_ORIGINAL_U1_ID_REQUIRED") and not got["effects"] and not got["gets"]
        rows.append(("U1-IDS", "same-properties replaced ID " + menu + " " + original_id, ok,
                     f"error={got['error']} effects={len(got['effects'])} property_gets={len(got['gets'])}"))
        row[".id"] = original_id
        assert offered == base
        restored = execute(text, offered)
        ok, detail = check_09_healthy(kit, restored)
        rows.append(("U1-IDS", "same original restored " + menu + " " + original_id, ok, detail))
    # Idempotence is original absence, not a same-name replacement or a renamed still-present original ID.
    absent = copy.deepcopy(base)
    absent["/container"] = [row for row in absent["/container"] if row["name"] != "trader-si9b-ws"]
    got = execute(text, absent)
    rows.append(("U1-IDS", "known original absent without same-name replacement", got["error"] is None, f"error={got['error']}"))
    renamed = copy.deepcopy(base)
    next(row for row in renamed["/container"] if row["name"] == "trader-si9b-ws")["name"] = "renamed-original"
    got = execute(text, renamed)
    rows.append(("U1-IDS", "original ID still present under changed name is not absence", got["error"] is not None and got["error"].startswith("SI9B_ORIGINAL_U1_ID_REQUIRED") and not got["effects"], f"error={got['error']}"))
    duplicate = copy.deepcopy(base)
    copied = copy.deepcopy(next(row for row in duplicate["/container"] if row["name"] == "trader-si9b-ws"))
    copied[".id"] = "*duplicate"
    duplicate["/container"].append(copied)
    got = execute(text, duplicate)
    rows.append(("U1-IDS", "duplicate same-name row preflights before all removals", got["error"] == "SI9B_NOT_UNIQUE ws" and not got["effects"], f"error={got['error']}"))
    return rows


def control_rows_between_removes(kit: Kit, text: str) -> list[tuple]:
    base = state_before_09(kit.owned)
    rows = []
    original = execute(text, base)
    ok, detail = check_09_healthy(kit, original)
    rows.append(("EACH-REMOVE", "original healthy still removes exactly54 owned objects", ok, detail))
    for field in (".id", "root-dir", "layer-dir", "interface", "tag", "config:layer-dir", "config:tmpdir"):
        changed = {"done": False, "old": None}
        def mutate_after_first(tables):
            if changed["done"]:
                return
            changed["done"] = True
            target = tables["/container/config"][0] if field.startswith("config:") else next(row for row in tables["/container"] if row["name"] == "trader-si9b-wsx")
            key = field.split(":", 1)[1] if field.startswith("config:") else field
            changed["old"] = target[key]
            target[key] = "*changed-after-prefix" if key == ".id" else "SIM-CHANGED-AFTER-LEGITIMATE-PREFIX"
        got = execute(text, base, (("REMOVED", mutate_after_first),))
        remaining = any(row["name"] == "trader-si9b-wsx" for row in got["tables"]["/container"])
        first_only = len(got["removed"]) == 1 and got["removed"][0][0] == "/container" and got["removed"][0][1]["name"] == "trader-si9b-ws"
        code = got["error"] or ""
        expected = code.startswith("SI9B_ORIGINAL_U1_ID_REQUIRED") if field == ".id" else (
            code.startswith("SI9B_ORIGINAL_U1_FIELDS_REQUIRED") or field == "root-dir" and code.startswith("SI9B_FOREIGN_ROOT"))
        rows.append(("EACH-REMOVE", "after first legitimate remove changes only " + field, bool(expected and first_only and remaining),
                     f"error={got['error']} removed={len(got['removed'])} changed_target_kept={remaining}"))
        if not remaining:
            rows.append(("EACH-REMOVE", "exact remaining-original restoration after " + field, False,
                         "changed original was already deleted; no fabricated replacement/restoration"))
            continue
        target = got["tables"]["/container/config"][0] if field.startswith("config:") else next(row for row in got["tables"]["/container"] if row["name"] == "trader-si9b-wsx")
        key = field.split(":", 1)[1] if field.startswith("config:") else field
        target[key] = changed["old"]
        restored = execute(text, got["tables"])
        rows.append(("EACH-REMOVE", "exact remaining-original restoration after " + field,
                     restored["error"] is None and len(restored["removed"]) == 53,
                     f"error={restored['error']} remaining_removals={len(restored['removed'])}"))
    return rows


ROLE_PREFIX_TARGETS = {
    "02-probe.rsc": "probe", "03-ws-first.rsc": "ws", "04-ws-restart-ws3.rsc": "ws",
    "05-wsx-fresh-sbun.rsc": "wsx", "06-sbox-neg.rsc": "sbox", "07-sbox-pos.rsc": "sbox",
    "08-sbox-restart.rsc": "sbox", **{f"S-{role}.rsc": role for role in ("ws", "wsx", "sbox", "probe")},
}


def role_prefix_state(kit: Kit, file_name: str) -> dict:
    state = state_before_09(kit.owned)
    target = next(row for row in state["/container"] if row["name"] == "trader-si9b-" + ROLE_PREFIX_TARGETS[file_name])
    if file_name == "07-sbox-pos.rsc":
        target["mountlists"] = "si9b-sbrw"  # exact prior original06 assignment
    elif file_name == "08-sbox-restart.rsc":
        target["mountlists"] = "si9b-sb"    # exact prior original07 assignment
    if file_name.startswith("S-"):
        target["status"] = "running"      # explicit DATA model of the original process being stopped
    return state


def control_rows_role_fields(kit: Kit, file_name: str, text: str) -> list[tuple]:
    base = role_prefix_state(kit, file_name)
    role = "trader-si9b-" + ROLE_PREFIX_TARGETS[file_name]
    rows = []
    healthy = execute(text, base, first_effect_only=True)
    ok = healthy["error"] is None and healthy["prefix_reached"] and len(healthy["effects"]) == 1
    rows.append(("ROLE-FIRST-ACT", file_name + " original healthy reaches exact parsed first act", ok,
                 f"error={healthy['error']} effects={healthy['effects']} scope={healthy['scope']}"))
    for field in (".id", "root-dir", "layer-dir", "interface", "tag"):
        offered = copy.deepcopy(base)
        target = next(row for row in offered["/container"] if row["name"] == role)
        original = target[field]
        target[field] = "*foreign-id" if field == ".id" else "SIM-CHANGED-" + field
        got = execute(text, offered, first_effect_only=True)
        code = "SI9B_ORIGINAL_U1_ID_REQUIRED" if field == ".id" else "SI9B_ORIGINAL_U1_FIELDS_REQUIRED"
        ok = got["error"] is not None and got["error"].startswith(code) and not got["effects"]
        rows.append(("ROLE-FIRST-ACT", file_name + " single changed " + field, ok, f"error={got['error']} effects={len(got['effects'])}"))
        target[field] = original
        assert offered == base
    for field in ("layer-dir", "tmpdir"):
        offered = copy.deepcopy(base)
        offered["/container/config"][0][field] = "SIM-FOREIGN-CONFIG"
        got = execute(text, offered, first_effect_only=True)
        rows.append(("ROLE-FIRST-ACT", file_name + " changed original config " + field,
                     got["error"] is not None and got["error"].startswith("SI9B_ORIGINAL_U1_FIELDS_REQUIRED") and not got["effects"],
                     f"error={got['error']}"))
    if not file_name.startswith("S-"):
        for field in ("mountlists", "envlists"):
            offered = copy.deepcopy(base)
            next(row for row in offered["/container"] if row["name"] == role)[field] = "foreign-unscripted"
            got = execute(text, offered, first_effect_only=True)
            rows.append(("ROLE-FIRST-ACT", file_name + " rejects unscripted prior " + field,
                         got["error"] is not None and got["error"].startswith("SI9B_SCRIPTED_TRANSITION_REQUIRED") and not got["effects"],
                         f"error={got['error']}"))
    restored = execute(text, base, first_effect_only=True)
    rows.append(("ROLE-FIRST-ACT", file_name + " exact original restoration reaches first act",
                 restored["error"] is None and restored["prefix_reached"] and len(restored["effects"]) == 1,
                 f"error={restored['error']}"))
    return rows


def control_rows_carrier(kit: Kit, text: str, text09: str) -> list[tuple]:
    base = state_before_10(execute(text09, state_before_09(kit.owned))["tables"], kit.r8, kit.size)
    rows = []
    healthy = execute(text, base)
    original_container = next(row for row in base["/container"] if row["name"] == "trader-test")
    original_mount = next(row for row in base["/container/mounts"] if row["list"] == "test" and row["dst"] == "/data")
    same = original_container in healthy["tables"]["/container"] and original_mount in healthy["tables"]["/container/mounts"]
    rows.append(("CARRIER", "exact original carrier permits owned strict-descendant cleanup without touching carrier", healthy["error"] is None and same and not file_present(healthy["tables"], kit.run_dir), f"error={healthy['error']} carrier_unchanged={same}"))
    for menu, key, value in (
        ("/container", ".id", "*foreign-carrier"), ("/container", "root-dir", "nvme1/other"),
        ("/container", "tag", "different-image"), ("/container", "mountlists", "foreign"),
        ("/container/mounts", ".id", "*foreign-mount"), ("/container/mounts", "list", "foreign"),
        ("/container/mounts", "src", "nvme1/test/other"), ("/container/mounts", "dst", "/other"),
        ("/container/mounts", "mode", "ro"),
    ):
        state = copy.deepcopy(base)
        row = next(row for row in state[menu] if (row.get("name") == "trader-test" if menu == "/container" else row.get("list") == "test" and row.get("dst") == "/data"))
        row[key] = value
        got = execute(text, state)
        rows.append(("CARRIER", menu + " changed " + key, got["error"] == "SI9B_CARRIER_CHANGED_HELD" and not got["removed"],
                     f"error={got['error']} removes={len(got['removed'])}"))
    def change_between_passes(tables):
        next(row for row in tables["/container"] if row["name"] == "trader-test")["tag"] = "changed-after-first-pass"
    got = execute(text, base, (("SI9B-RUNDIR-CENSUS pass 1", change_between_passes),))
    rows.append(("CARRIER", "carrier image changes between two complete censuses", got["error"] == "SI9B_CARRIER_CHANGED_HELD" and file_present(got["tables"], kit.run_dir), f"error={got['error']}"))
    for src in ("nvme1/test/data", kit.run_dir, kit.run_dir + "/ws"):
        state = copy.deepcopy(base)
        state["/container/mounts"].append({".id": "*intruder", "list": "foreign-extra", "src": src, "dst": "/intruder", "mode": "rw"})
        got = execute(text, state)
        rows.append(("CARRIER", "unissued extra mount " + src, got["error"] == "SI9B_RUN_DIR_REFERENCED_HELD" and file_present(got["tables"], kit.run_dir), f"error={got['error']}"))
    return rows


def control_rows_setup(kit: Kit, text: str) -> list[tuple]:
    # Execute the actual entire guard prefix; do not model or perform the subsequent setup effects.
    prefix = text[:text.index("/interface/veth/add")] + "}\n"
    state = state_before_09(kit.owned)
    for menu, prop in (("/container", "name"), ("/container/mounts", "list"), ("/container/envs", "list"), ("/interface/veth", "name")):
        state[menu] = [row for row in state[menu] if "si9b" not in str(row.get(prop))]
    state["/interface"] = copy.deepcopy(state["/interface/veth"])
    sources = {row["src"] for row in kit.owned["mounts"]}
    fresh = {f"nvme1/test/data/si9b/fresh/{n}" for n in ("si", "out")}
    existing = sorted(sources | {"nvme1/test/data/si9b/fresh", kit.run_dir, *[kit.run_dir + "/" + n for n in ("ws", "wsx", "sbox", "probe", "layers")]})
    state["/file"] = [{".id": f"*file{i}", "name": src, "type": "directory"} for i, src in enumerate(existing)]
    state["/file"].append({".id": "*tar", "name": f"nvme1/trader-vps-si9b-{kit.r8}-arm64.tar", "size": kit.size, "type": "file"})
    cases = [("healthy original prepared paths pass guards with no effects", lambda st: None, None)]
    for menu, row, word in (
        ("/container", {"name": "trader-si9b-ws"}, "SI9B_NAME_COLLISION"),
        ("/interface", {"name": "veth-si9b-ws"}, "SI9B_IFACE_COLLISION"),
        ("/interface/veth", {"address": "172.31.8.19/24"}, "SI9B_SUBNET_COLLISION"),
        ("/container/mounts", {"list": "si9b-foreign"}, "SI9B_MOUNT_COLLISION"),
        ("/container/envs", {"list": "si9b-foreign"}, "SI9B_ENV_COLLISION"),
        ("/file", {"name": kit.old_run_dir}, "SI9B_RUN_DIR_EXISTS_PRESERVE_IT"),
    ):
        def add(st, menu=menu, row=row):
            st[menu].append({".id": "*collision", **row})
        cases.append((word, add, word))
    def missing_tar(st):
        st["/file"] = [row for row in st["/file"] if row[".id"] != "*tar"]
    def wrong_size(st):
        next(row for row in st["/file"] if row[".id"] == "*tar")["size"] += 1
    def wrong_prepared_type(st):
        next(row for row in st["/file"] if row["name"] == kit.run_dir)["type"] = "file"
    cases.append(("prepared name is not a directory", wrong_prepared_type, "SI9B_PREPARED_RUN_DIR_REQUIRED"))
    cases.extend((("missing original tar", missing_tar, "SI9B_COPY_EXACT_IMAGE_FIRST"),
                  ("wrong original size", wrong_size, "SI9B_IMAGE_SIZE_REFUSED")))
    for src in existing:
        def missing(st, src=src):
            st["/file"] = [row for row in st["/file"] if row["name"] != src]
        cases.append(("missing actual source " + src, missing, "SI9B_PREPARED_RUN_DIR_REQUIRED" if src == kit.run_dir else "SI9B_LAYOUT_ABSENT " + src))
    rows = []
    for name, alter, expected in cases:
        offered = copy.deepcopy(state); alter(offered)
        got = execute(prefix, offered)
        ok = ((got["error"] is None) if expected is None else (got["error"] is not None and got["error"].startswith(expected))) and not got["removed"]
        rows.append(("SETUP-PREFIX", name, ok, f"error={got['error']} removes={len(got['removed'])}"))
    return rows


def control_rows_one(kit: Kit, text: str) -> list[tuple]:
    guard = next((line for line in text.splitlines() if "SI9B_ONE_AT_A_TIME_REFUSED" in line), None)
    if guard is None:
        return [("Q13", "actual four-name guard required", False, "missing guard")]
    base = state_before_09(kit.owned)
    rows = []
    got = execute("{\n" + guard + "\n}\n", base)
    rows.append(("Q13", "all four actually stopped", got["error"] is None and not got["removed"], f"error={got['error']}"))
    for name in ("trader-si9b-ws", "trader-si9b-wsx", "trader-si9b-sbox", "trader-si9b-probe"):
        for status in ("running", "error", "extracting"):
            state = copy.deepcopy(base)
            next(row for row in state["/container"] if row["name"] == name)["status"] = status
            got = execute("{\n" + guard + "\n}\n", state)
            expected = "SI9B_ONE_AT_A_TIME_REFUSED " + name
            rows.append(("Q13", name + " " + status, got["error"] == expected and not got["removed"], f"error={got['error']}"))
    return rows


def control_rows_wait(kit: Kit, text: str, text09: str) -> list[tuple]:
    base = state_before_10(execute(text09, state_before_09(kit.owned))["tables"], kit.r8, kit.size)
    rows = []
    for path, code in ((f"nvme1/trader-vps-si9b-{kit.r8}-arm64.tar", "SI9B_TAR_STILL_PRESENT_HELD"),
                       (kit.run_dir, "SI9B_RUN_DIR_STILL_PRESENT_HELD")):
        for finish in (True, False):
            original = copy.deepcopy(next(row for row in base["/file"] if row["name"] == path))
            progress = {"started": False, "ticks": 0}
            def removed(tables):
                if not progress["started"] and not file_present(tables, path):
                    progress["started"] = True
                    tables["/file"].append(copy.deepcopy(original))
            def tick(tables):
                if progress["started"]:
                    progress["ticks"] += 1
                    if finish and progress["ticks"] == 2:
                        tables["/file"][:] = [row for row in tables["/file"] if row["name"] != path]
            got = execute(text, base, (("REMOVED", removed), ("DELAY", tick)))
            expected = None if finish else code
            deletes = sum(menu == "/file" and row["name"] == path for menu, row in got["removed"])
            ok = got["error"] == expected and deletes == 1 and progress["ticks"] == (2 if finish else 12)
            rows.append(("PRESENCE-WAIT", f"{path} deferred deletion completes={finish}; one remove only", ok,
                         f"error={got['error']} ticks={progress['ticks']} removes={deletes}"))
    return rows


def control_rows_window(text: str) -> list[tuple]:
    lines = text.splitlines()
    begin = next(i for i, line in enumerate(lines) if ":local marker" in line)
    end = next(i for i, line in enumerate(lines) if "SI9B-LOG-WINDOW-END" in line)
    subject = '{\n:local L "si9b-ws"\n' + "\n".join(lines[begin:end + 2]) + "\n}\n"
    mark = "SI9B-MARK 9d92eeda U2 si9b-ws"
    payload = ["SI9B-PROBE-BEGIN", "SI9B-PROBE-END", "SI9B-PROBE-RESULT child 0"]
    rows = []
    for name, messages, expected_error in (
        ("complete current window excludes old/unrelated lines", ["SI9B-OLD", mark, payload[0], "SYNTHETIC-UNRELATED-DO-NOT-PRINT", *payload[1:]], None),
        ("missing original marker", payload, "SI9B_LOG_WINDOW_INCOMPLETE"),
        ("duplicate marker", [mark, mark, *payload], "SI9B_LOG_WINDOW_INCOMPLETE"),
        ("missing child completion", [mark, *payload[:2]], "SI9B_PROBE_CHILD_WAIT_REQUIRED"),
        ("actual child nonzero", [mark, *payload[:2], "SI9B-PROBE-RESULT child 78"], "SI9B_PROBE_CHILD_WAIT_REQUIRED"),
        ("duplicate actual child completion", [mark, *payload, payload[-1]], "SI9B_PROBE_CHILD_WAIT_REQUIRED"),
    ):
        got = execute(subject, {"/log": [{".id": f"*{n}", "message": value} for n, value in enumerate(messages)]})
        if expected_error is not None:
            ok = got["error"] == expected_error
        else:
            expected = ["SI9B-LOG-WINDOW-BEGIN 9d92eeda U2 si9b-ws", mark, *payload,
                        "SI9B-LOG-WINDOW-END 9d92eeda U2 si9b-ws lines 4"]
            ok = got["error"] is None and got["puts"] == expected
        rows.append(("PROBE-WINDOW", name, ok, f"error={got['error']} puts={len(got['puts'])}"))
    return rows


def control_rows_poll(text: str) -> list[tuple]:
    rows = []
    loops = [line.strip() for line in text.splitlines() if ":for i from=1 to=24" in line]
    for index, loop in enumerate(loops):
        marker = re.search(r'message="(SI9B-MARK [^"]+)"', loop)
        word = re.search(r'\$msg ~ "([^"]+)"', loop) or re.search(r'message~"([^"]+)"', loop)
        if marker is None or word is None:
            rows.append(("MARKER-POLL", f"poll {index} has bounded marker-relative subject", False, "missing exact subject"))
            continue
        mark, ready = marker[1], word[1]
        for label, messages, expected, error in (
            ("new matching row after marker despite older matching row eviction", [mark, ready], "true", None),
            ("only old matching row before marker", [ready, mark], "false", None),
            ("marker evicted", [ready], None, "SI9B_LOG_MARKER_LOST_OR_DUPLICATE"),
            ("duplicate marker", [mark, mark, ready], None, "SI9B_LOG_MARKER_LOST_OR_DUPLICATE"),
        ):
            tables = {"/log": [{".id": f"*{n}", "message": msg} for n, msg in enumerate(messages)]}
            # n0 belongs to the rejected old count algorithm; it lets that counterfactual execute meaningfully.
            subject = "{\n:local ok false\n:local n0 1\n" + loop + "\n:put $ok\n}\n"
            got = execute(subject, tables)
            ok = got["error"] is None and got["puts"] == [expected] if error is None else (
                got["error"] is not None and got["error"].startswith(error))
            rows.append(("MARKER-POLL", f"poll {index} {label}", ok, f"error={got['error']} puts={got['puts']}"))
    return rows


# --- static controls of the kit bytes ---------------------------------------------------------------------


def static_rows(kit: Kit, text: dict[str, str], listing: dict[str, str], verify: list[str]) -> list[tuple]:
    rows = []
    for lst, label in (("si9b-sbox", "public KAT tvk1 text"), ("si9b-wsk", "public workshop placeholder")):
        holders = sorted(name for name, body in text.items() if kit.secret_by_list[lst] in body)
        rows.append(("STATIC", f"the {label} occurs only in 01-setup.rsc and 09-rollback.rsc",
                     holders == ["01-setup.rsc", "09-rollback.rsc"], f"files={holders}"))
    bad = sorted(name for name, digest in listing.items()
                 if hashlib.sha256(text[name].encode("utf-8")).hexdigest() != digest)
    rows.append(("STATIC", "KIT.json binds the sha256 of every kit file", not bad, f"differing={bad}"))
    # Only the files the user reads or types carry placeholders (this controller only names them).
    found = sorted({m for name, body in text.items() if name.endswith((".rsc", ".txt", ".md"))
                    for m in re.findall(r"<<VERIFY:([A-Z_]+)", body)})
    rows.append(("STATIC", "every VERIFY placeholder in the kit is listed in KIT.json and every listed one occurs",
                 found == sorted(verify), f"found={found} listed={sorted(verify)}"))
    made = {(r["list"], r["dst"], r["src"], r["mode"]) for r in kit.owned["mounts"]}
    pattern = (r'list="(\S+)" and dst="(\S+)"\]; .*?\$s != "(\S+)"\) && .*?'
               r'\[/container/mounts/get \$m mode\] != "(\S+)"\)')
    removed = set(re.findall(pattern, text["09-rollback.rsc"]))
    envs_made = {(r["list"], r["key"], r["value"]) for r in kit.owned["envs"]}
    envs_removed = set(re.findall(
        r'/container/envs/find where list="(\S+)" and key="(\S+)"\];.*?/container/envs/get \$e value\] != "([^"]*)"',
        text["09-rollback.rsc"]))
    rows.append(("STATIC", "09 removes exactly the 41 mount and 5 env rows 01 creates, with mode and value",
                 removed == made and envs_removed == envs_made,
                 f"mount_blocks={len(removed)}/{len(made)} env_blocks={len(envs_removed)}/{len(envs_made)}"))
    names = native_kit_names(kit.kit["inputs"]["native_tables"])
    rsc = sorted(name for name in listing if name.endswith(".rsc"))
    rows.append(("STATIC", "the .rsc set equals the hash-pinned native table", bool(names) and rsc == sorted(names),
                 f"kit={len(rsc)} native={len(names)}"))
    setup = text["01-setup.rsc"]
    rows.append(("STATIC", "01 never creates directories through RouterOS", "/file/add" not in setup and "type=directory" not in setup, "original native prepare owns exact directory creation"))
    rows.append(("STATIC", "old outside-data root remains refused", kit.old_run_dir in setup and "SI9B_RUN_DIR_EXISTS_PRESERVE_IT" in setup, "old and new roots cannot coexist"))
    first_effect = min(setup.find(word) for word in ("/file/add", "/interface/veth/add", "/container/envs/add", "/container/mounts/add", "/container/add") if word in setup)
    for code in ("SI9B_NAME_COLLISION", "SI9B_IFACE_COLLISION", "SI9B_SUBNET_COLLISION", "SI9B_MOUNT_COLLISION",
                 "SI9B_ENV_COLLISION", "SI9B_RUN_DIR_EXISTS_PRESERVE_IT", "SI9B_PREPARED_RUN_DIR_REQUIRED",
                 "SI9B_COPY_EXACT_IMAGE_FIRST", "SI9B_IMAGE_SIZE_REFUSED"):
        position = setup.find(code)
        rows.append(("STATIC", "01 pre-effect " + code, 0 <= position < first_effect, f"guard={position} first_effect={first_effect}"))
    sources = {row["src"] for row in kit.owned["mounts"]}
    fresh = {f"nvme1/test/data/si9b/fresh/{n}" for n in ("si", "out")}
    for src in sorted(sources | {"nvme1/test/data/si9b/fresh", kit.run_dir, *[kit.run_dir + "/" + n for n in ("ws", "wsx", "sbox", "probe", "layers")]}):
        pos = setup.find("SI9B_LAYOUT_ABSENT " + src + '"')
        rows.append(("STATIC", "01 existing source before effects " + src, 0 <= pos < first_effect, f"position={pos}"))
    first_mount = setup.find("/container/mounts/add")
    for src in sorted(sources):
        pos = setup.rfind("SI9B_LAYOUT_ABSENT " + src + '"', 0, first_mount)
        rows.append(("STATIC", "01 every source before mount add " + src, pos >= 0, f"position={pos}"))
    for name, body in text.items():
        if not name.endswith(".rsc") or "/container/start" not in body:
            continue
        guard = next((line for line in body.splitlines() if "SI9B_ONE_AT_A_TIME_REFUSED" in line), "")
        valid = all(n in guard for n in ("trader-si9b-ws", "trader-si9b-wsx", "trader-si9b-sbox", "trader-si9b-probe"))
        valid = valid and "V_STOPPED:$o" in guard and body.find(guard) < body.find("/container/start")
        rows.append(("STATIC", name + " four-name Q13 guard precedes first start", bool(guard) and valid, "actual rendered guard"))
    return rows


def native_kit_names(binding: dict | None = None) -> list[str]:
    if binding is None:
        binding = json.loads((HERE / "KIT.json").read_text(encoding="utf-8"))["inputs"]["native_tables"]
    source = Path(binding["path"])
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != binding["sha256"]:
        raise ValueError("NATIVE_TABLE_SOURCE_HASH_MISMATCH")
    tree = ast.parse(raw.decode("utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_si9b_tables")
    ret = next(n for n in ast.walk(fn) if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict))
    for key, value in zip(ret.value.keys, ret.value.values, strict=True):
        if key is not None and ast.literal_eval(key) == "kit":
            return list(ast.literal_eval(value))
    return []


def native_hash_rows(reader, binding: dict) -> list[tuple]:
    accepted = reader(binding)
    rows = [("NATIVE-PIN", "actual exact native source bytes parse", bool(accepted), f"names={len(accepted)}")]
    bad = {**binding, "sha256": "0" * 64}
    refusal = None
    try:
        reader(bad)
    except ValueError as exc:
        refusal = str(exc)
    rows.append(("NATIVE-PIN", "wrong native source hash refuses before AST use", refusal == "NATIVE_TABLE_SOURCE_HASH_MISMATCH", f"refusal={refusal}"))
    return rows


# --- mutants ----------------------------------------------------------------------------------------------


def design_original(kit: Kit, key_prefix: str) -> str:
    raw = DESIGN.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DESIGN_SHA256:
        raise SystemExit("design v2 bytes differ from the pinned sha256")
    files = json.loads(raw)["routeros_kit"]["files"]
    lines = next(v for k, v in files.items() if k.startswith(key_prefix))
    text = "\n".join(lines) + "\n"
    return (text.replace("{R8}", kit.r8).replace("{BYTES}", str(kit.size))
            .replace("{V_STOPPED}", "<<VERIFY:V_STOPPED:$c>>"))


def edit(text: str, old: str, new: str, count: int) -> str:
    if text.count(old) != count:
        raise SystemExit(f"mutant anchor matched {text.count(old)} times, expected {count}: {old[:60]!r}")
    return text.replace(old, new)


def mutants(kit: Kit) -> list[tuple[str, str, str, str]]:
    """(name, file, mutated text, family the mutant must turn RED)."""
    t09, t10 = kit.text["09-rollback.rsc"], kit.text["10-files.rsc"]
    no_mode, n_mode = re.subn(r' :if \(\[/container/mounts/get \$m mode\] != "(?:rw|ro)"\) do=\{ :error "[^"]+" \};', "", t09)
    no_value, n_value = re.subn(r':if \(\[/container/envs/get \$e value\] != "[^"]*"\) do=\{ :error "[^"]+" \}; ', "", t09)
    if (n_mode, n_value) != (41, 5):
        raise SystemExit(f"mutant anchors matched {n_mode} mode and {n_value} value comparisons, expected 41 and 5")
    under = "([:pick $q 0 [:len $Rq]] = $Rq)"
    out = [
        ("design-v2 09 template (no mode, no value compare)", "09-rollback.rsc",
         design_original(kit, "09-rollback.rsc"), "B2-CLEAN3"),
        ("design-v2 09 template (no mode, no value compare)", "09-rollback.rsc",
         design_original(kit, "09-rollback.rsc"), "B2-CLEAN2"),
        ("09 without the 41 mode comparisons", "09-rollback.rsc", no_mode, "B2-CLEAN3"),
        ("09 without the 5 value comparisons", "09-rollback.rsc", no_value, "B2-CLEAN2"),
        ("design-v2 10 template (name absence then remove)", "10-files.rsc",
         design_original(kit, "10-files.rsc"), "B2-CLEAN1"),
        ("10 without the pass-2 identity recheck", "10-files.rsc",
         edit(t10, ':if ($sig != $first) do={ :error "SI9B_RUN_DIR_CHANGED_HELD" }', "", 1), "B2-CLEAN1"),
        ("10 with a raw prefix instead of whole components", "10-files.rsc",
          edit(t10, under, "([:pick $q 0 ([:len $Rq] - 1)] = [:pick $Rq 0 ([:len $Rq] - 1)])", 5), "B2-CLEAN1"),
        ("10 without the ancestor test", "10-files.rsc", edit(t10, " || ([:pick $Rq 0 [:len $q]] = $q)", "", 5),
         "B2-CLEAN1"),
        ("10 without the non-canonical path tests", "10-files.rsc",
          edit(edit(edit(t10, '([:typeof [:find $q "//" -1]] != "nil") || ', "", 5),
                    '([:typeof [:find $q "/./" -1]] != "nil") || ', "", 5),
               '([:typeof [:find $q "/../" -1]] != "nil") || ', "", 5), "B2-CLEAN1"),
        ("10 without the layer-dir census", "10-files.rsc",
         edit(t10, "[:tostr [/container/get $c layer-dir]]", '"nvme1/none"', 1), "B2-CLEAN1"),
        ("10 without the mount-src census", "10-files.rsc",
         edit(t10, "[:tostr [/container/mounts/get $m src]]", '"nvme1/none"', 1), "B2-CLEAN1"),
        ("10 without the owned-entry census", "10-files.rsc",
         edit(t10, ':if ($foreign != 0) do={ :error "SI9B_RUN_DIR_FOREIGN_ENTRY_HELD" }', "", 1), "B2-CLEAN1"),
        ("10 without the directory type test", "10-files.rsc",
         edit(t10, ':error "SI9B_RUN_DIR_NOT_DIRECTORY_HELD"', ":set sig $sig", 1), "B2-CLEAN1"),
    ]
    return out


def main() -> int:
    kit = Kit()
    listing = {name: digest for name, digest in kit.kit["files"].items()}
    texts = dict(kit.text)
    verify = [row["name"] for row in kit.kit["verify"]]
    rows = control_rows_09(kit, texts["09-rollback.rsc"])
    rows += control_rows_10(kit, texts["10-files.rsc"], texts["09-rollback.rsc"])
    rows += control_rows_carrier(kit, texts["10-files.rsc"], texts["09-rollback.rsc"])
    rows += control_rows_setup(kit, texts["01-setup.rsc"])
    rows += control_rows_one(kit, texts["03-ws-first.rsc"])
    rows += control_rows_window(texts["02-probe.rsc"])
    rows += control_rows_wait(kit, texts["10-files.rsc"], texts["09-rollback.rsc"])
    for name, body in texts.items():
        if name.endswith(".rsc"):
            rows += control_rows_poll(body)
    rows += native_hash_rows(native_kit_names, kit.kit["inputs"]["native_tables"])
    rows += static_rows(kit, texts, listing, verify)
    failed = [row for row in rows if not row[2]]
    for family, name, ok, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'} [{family}] {name} :: {detail}")

    # Mutants: each must turn at least one control of its family RED.
    mutant_rows = []
    for name, file_name, text, family in mutants(kit):
        if file_name == "09-rollback.rsc":
            got = control_rows_09(kit, text)
        else:
            got = control_rows_10(kit, text, texts["09-rollback.rsc"])
        red = [row[1] for row in got if family in row[0] and not row[2]]
        mutant_rows.append((name, family, len(red), red[:2]))
    envless, env_deleted = re.subn(r'^:if .*SI9B_ENV_STILL_REFERENCED.*\n', "", texts["09-rollback.rsc"], count=1, flags=re.M)
    assert env_deleted == 1
    reds = [row[1] for row in control_rows_09(kit, envless) if row[0] == "ENV-REF" and not row[2]]
    mutant_rows.append(("09 without env-still-referenced guard", "ENV-REF", len(reds), reds[:2]))
    waitless, waits_deleted = re.subn(r'^:for wait from=1 to=12.*\n', "", texts["10-files.rsc"], flags=re.M)
    assert waits_deleted == 2
    reds = [row[1] for row in control_rows_wait(kit, waitless, texts["09-rollback.rsc"]) if not row[2]]
    mutant_rows.append(("10 without readonly asynchronous presence waits", "PRESENCE-WAIT", len(reds), reds[:2]))
    for name, body in texts.items():
        if not name.endswith(".rsc") or ":for i from=1 to=24" not in body:
            continue
        # The original count-based readiness predicate fails when an older matching row is evicted.
        changed, polls_changed = re.subn(r':local seen false; :foreach entry in=\[/log/find\].*? \} \} \} \}$',
                         ':if ([:len [/log/find where message~"WORKSHOP_BENCH_EXPORTED"]] > $n0) do={ :set ok true } } }',
                         body, flags=re.M)
        assert polls_changed > 0
        reds = [row[1] for row in control_rows_poll(changed) if not row[2]]
        mutant_rows.append((name + " replaced marker-relative poll with old count mechanism", "MARKER-POLL", len(reds), reds[:2]))
    carrierless, count = re.subn(r'^\s*:if .*SI9B_CARRIER_CHANGED_HELD.*\n', "", texts["10-files.rsc"], flags=re.M)
    assert count >= 10
    reds = [row[1] for row in control_rows_carrier(kit, carrierless, texts["09-rollback.rsc"]) if not row[2]]
    mutant_rows.append(("10 without exact original carrier checks", "CARRIER", len(reds), reds[:2]))
    windowless, count = re.subn(r'^  :if .*SI9B_LOG_WINDOW_INCOMPLETE.*\n', "", texts["02-probe.rsc"], count=1, flags=re.M)
    assert count == 1
    reds = [row[1] for row in control_rows_window(windowless) if not row[2]]
    mutant_rows.append(("U2 without unique original marker guard", "PROBE-WINDOW", len(reds), reds[:2]))
    pattern = '($seen && ($msg ~ "SI9B-|WORKSHOP_|SBOX_|SELFTEST_|CONSENT_|IMAGE |trader-si9b-"))'
    assert texts["02-probe.rsc"].count(pattern) == 1
    unfiltered = texts["02-probe.rsc"].replace(pattern, "($seen)")
    reds = [row[1] for row in control_rows_window(unfiltered) if not row[2]]
    mutant_rows.append(("U2 without original log-message filter", "PROBE-WINDOW", len(reds), reds[:2]))
    own_tree = ast.parse((HERE / "kit_controls.py").read_text(encoding="utf-8"))
    definition = next(node for node in own_tree.body if isinstance(node, ast.FunctionDef) and node.name == "native_kit_names")
    source = ast.get_source_segment((HERE / "kit_controls.py").read_text(encoding="utf-8"), definition)
    old = 'if hashlib.sha256(raw).hexdigest() != binding["sha256"]:\n        raise ValueError("NATIVE_TABLE_SOURCE_HASH_MISMATCH")'
    assert source is not None and source.count(old) == 1
    changed_source = source.replace(old, 'if False:\n        raise ValueError("NATIVE_TABLE_SOURCE_HASH_MISMATCH")')
    namespace = dict(globals())
    exec(compile(changed_source, "<native-hash-guard-deletion-mutant>", "exec"), namespace)
    reds = [row[1] for row in native_hash_rows(namespace["native_kit_names"], kit.kit["inputs"]["native_tables"]) if not row[2]]
    mutant_rows.append(("native table reader without actual hash guard", "NATIVE-PIN", len(reds), reds[:2]))
    # Static mutants: tampered in-memory copies. Content mutants come with a KIT.json listing recomputed over the
    # tampered bytes, so only the targeted content control can catch them; the binding mutant keeps the listing.
    def rebound(tampered: dict[str, str]) -> dict[str, str]:
        return {name: hashlib.sha256(tampered[name].encode("utf-8")).hexdigest() for name in listing}

    secret = kit.secret_by_list["si9b-sbox"]
    unlisted = "<<VERIFY:" + "UNLISTED>>"
    dropped = re.sub(r"^\{ :local m \[/container/mounts/find where list=\"si9b-sb\" and dst=\"/data/sb\"\].*\n",
                     "", texts["09-rollback.rsc"], count=1, flags=re.M)
    for label, tampered, keep_listing in (
        ("KAT text injected into the operator text",
         {**texts, "KIT-SI9-ROUTE-B.md": texts["KIT-SI9-ROUTE-B.md"] + secret}, False),
        ("one kit file changed after KIT.json", {**texts, "02-probe.rsc": texts["02-probe.rsc"] + "\n"}, True),
        ("an unlisted VERIFY placeholder", {**texts, "03-ws-first.rsc": texts["03-ws-first.rsc"] + unlisted + "\n"},
         False),
        ("one 09 mount block dropped", {**texts, "09-rollback.rsc": dropped}, False),
    ):
        bound = listing if keep_listing else rebound(tampered)
        base_static_red = {r[1] for r in static_rows(kit, texts, listing, verify) if not r[2]}
        static_red = [r[1] for r in static_rows(kit, tampered, bound, verify) if not r[2] and r[1] not in base_static_red]
        mutant_rows.append((label, "STATIC", len(static_red), static_red[:2]))
    extra = {**texts, "11-more.rsc": "{}\\n"}
    bound_extra = {**listing, "11-more.rsc": hashlib.sha256(extra["11-more.rsc"].encode("utf-8")).hexdigest()}
    # Run the extra-name input through the same actual static subject against the now-matching native14.
    native_red = [row[1] for row in static_rows(kit, extra, bound_extra, verify) if not row[2]]
    mutant_rows.append(("an extra .rsc name in KIT.json through actual static_rows", "STATIC", len(native_red), native_red[:2]))
    # Guard-deletion mutants enter the same content subject with correctly rebound hashes.
    targets = []
    for name, body in texts.items():
        for line in body.splitlines(keepends=True):
            if name.endswith(".rsc") and ((name == "01-setup.rsc" and ":error" in line) or "SI9B_ONE_AT_A_TIME_REFUSED" in line):
                targets.append((name, line))
    for index, (name, line) in enumerate(targets):
        changed = {**texts, name: texts[name].replace(line, "", 1)}
        reds = [row[1] for row in static_rows(kit, changed, rebound(changed), verify) if not row[2] and row[1] not in base_static_red]
        if name == "01-setup.rsc":
            reds += [row[1] for row in control_rows_setup(kit, changed[name]) if not row[2]]
        elif "SI9B_ONE_AT_A_TIME_REFUSED" in line:
            reds += [row[1] for row in control_rows_one(kit, changed[name]) if not row[2]]
        mutant_rows.append((f"pre-effect/Q13 guard deletion {index} in {name}", "STATIC", len(reds), reds[:2]))

    unkilled = [row for row in mutant_rows if row[2] == 0]
    for name, family, count, examples in mutant_rows:
        print(f"{'KILLED' if count else 'SURVIVED'} [{family}] mutant: {name} :: {count} control(s) RED, e.g. {examples}")
    families = {}
    for family, _name, ok, _detail in rows:
        families.setdefault(family, [0, 0])[0 if ok else 1] += 1
    summary = {
        "controls": len(rows),
        "controls_failed": len(failed),
        "per_family_pass_fail": families,
        "mutants": len(mutant_rows),
        "mutants_survived": len(unkilled),
    }
    verdict = "GREEN" if not failed and not unkilled else "RED"
    print("KIT-CONTROLS", verdict, json.dumps(summary, sort_keys=True))
    return 0 if verdict == "GREEN" else 1


if __name__ == "__main__":
    sys.exit(main())
