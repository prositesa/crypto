"""There is still no raw-send method on the stream seam (multi-venue plan MV5, mutation M5-3).

PING arrived with MV5 as a CONTROL MESSAGE (``StreamControl(ControlMethod.PING, ...)``, encoded per
dialect by ``encode_control``), not as a way to put text of the caller's choosing on the wire. The
Kraken ping (Kraken plan KR4) is a WebSocket protocol frame that the library's keepalive sends,
configured once in ``connect``; it adds no method and no wire write (mutation K4-3). A
session therefore still has one way to send: ``send_control(StreamControl)``. These checks read
the source of the seam, of the WebSocket implementation and of the contract fake. The sources are
found through the modules that are imported (``__file__`` or the import spec), so a scratch copy
of ``src`` on ``PYTHONPATH`` is the copy that is read.

Two layers. The first reads method NAMES (a method called ``send_text`` or ``ping``). The second,
added after the review of MV5 (a raw-send method named ``put`` passed the first layer), reads what
the code DOES, whatever the names:

* a module holds exactly the expected number of wire writes (an attribute of ``WIRE_WRITES``,
  called or only referenced): one in the WebSocket implementation and one in the fake, none in the
  seam;
* every wire write is called directly inside a session's ``send_control``, without keywords, and
  the text it sends is ``encode_control(c)``, where ``c`` is the ``StreamControl`` parameter or
  ``require_control`` of it;
* a session's public methods other than ``send_control`` take nothing but ``self``;
* a session reaches no attribute by a name computed at run time (``getattr`` and its kin).
"""

import ast
import importlib.util
import inspect
import re
import typing
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import stream_seam
from trader_domain.stream_seam import StreamControl, StreamSession, StreamTransport

SESSION_MEMBERS = frozenset(
    {
        "frames_received",
        "bytes_received",
        "negotiated_compression",
        "receive",
        "send_control",
        "close",
        "abort",
    }
)
# A method name that says it puts something on the wire, other than ``send_control``.
RAW_SEND = re.compile(r"send|write|raw|emit|transmit|text|bytes|ping|frame", re.IGNORECASE)
# What a session class may name that matches the pattern above without sending anything.
NOT_A_SEND = frozenset({"send_control", "frames_received", "bytes_received"})

WIRE_WRITES = frozenset(
    {
        # the websockets connection
        "send",
        "ping",
        "pong",
        # its sans-I/O protocol
        "send_text",
        "send_binary",
        "send_frame",
        "send_continuation",
        "send_ping",
        "send_pong",
        "send_close",
        "send_data",
        # an asyncio transport, a stream writer, a socket
        "write",
        "writelines",
        "sendall",
        "sendto",
        "sendmsg",
        "sendfile",
        "send_bytes",
        # the server side of the contract fake
        "accept_control",
    }
)
"""The attribute names through which text or bytes reach a connection (the library APIs, which do
not change when a method of ours is renamed)."""
DYNAMIC_ACCESS = frozenset(
    {
        "getattr",
        "setattr",
        "delattr",
        "vars",
        "eval",
        "exec",
        "compile",
        "__import__",
        "__getattribute__",
        "__dict__",
        "attrgetter",
        "methodcaller",
    }
)
"""Ways to reach an attribute whose name is computed at run time, which no static check can read."""


def module_source(module_name: str) -> Path:
    spec = importlib.util.find_spec(module_name)
    assert spec is not None
    assert spec.origin is not None
    return Path(spec.origin)


SOURCES = {
    "stream_seam": Path(stream_seam.__file__),
    "ws_transport": module_source("trader.adapters.base.transport.ws_transport"),
    "contract_fake": PROJECT_ROOT / "tests" / "contract" / "stream" / "fakes.py",
}
EXPECTED_WIRE_WRITES = {"stream_seam": 0, "ws_transport": 1, "contract_fake": 1}

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


def session_classes_in(tree: ast.Module) -> list[ast.ClassDef]:
    """The classes of ``tree`` that are sessions: they define ``send_control``."""
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and any(
            isinstance(item, FunctionNode) and item.name == "send_control" for item in node.body
        )
    ]


def session_classes(path: Path) -> list[ast.ClassDef]:
    return session_classes_in(ast.parse(path.read_text(encoding="utf-8")))


def methods(node: ast.ClassDef) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    return [item for item in node.body if isinstance(item, FunctionNode)]


# --- the behavioural check -----------------------------------------------------------------------


def control_names(send: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """The names in ``send_control`` that hold the control: the parameter, and a local bound only
    to ``require_control(parameter)``. A name bound to anything else is not one."""
    parameter = send.args.args[-1].arg
    checks = [
        node.targets[0]
        for node in ast.walk(send)
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "require_control"
        and len(node.value.args) == 1
        and isinstance(node.value.args[0], ast.Name)
        and node.value.args[0].id == parameter
        and not node.value.keywords
    ]
    checked = {target.id for target in checks}
    rebound = {
        node.id
        for node in ast.walk(send)
        if isinstance(node, ast.Name)
        and isinstance(node.ctx, ast.Store)
        and not any(node is target for target in checks)
    }
    return ({parameter} | checked) - rebound


def write_problems(
    node: ast.Attribute, parents: dict[ast.AST, ast.AST], sessions: list[ast.ClassDef]
) -> list[str]:
    """Why the wire write ``node`` is not THE one write of a session (empty when it is)."""
    scope = parents.get(node)
    while scope is not None and not isinstance(scope, FunctionNode | ast.Lambda | ast.ClassDef):
        scope = parents.get(scope)
    if not isinstance(scope, FunctionNode) or scope.name != "send_control":
        return [f".{node.attr} outside send_control"]
    if not any(parents.get(scope) is session for session in sessions):
        return [f".{node.attr} in a send_control that is not a session method"]
    call = parents.get(node)
    if not isinstance(call, ast.Call) or call.func is not node:
        return [f".{node.attr} referenced, not called"]
    if call.keywords or not call.args or any(isinstance(arg, ast.Starred) for arg in call.args):
        return [f".{node.attr} called with keywords, unpacking or nothing"]
    allowed = control_names(scope)
    *others, text = call.args
    problems = []
    if not (
        isinstance(text, ast.Call)
        and isinstance(text.func, ast.Name)
        and text.func.id == "encode_control"
        and len(text.args) == 1
        and not text.keywords
        and isinstance(text.args[0], ast.Name)
        and text.args[0].id in allowed
    ):
        problems.append(f".{node.attr} sends something other than encode_control of the control")
    if not all(isinstance(arg, ast.Name) and arg.id in allowed for arg in others):
        problems.append(f".{node.attr} is given something other than the control")
    return problems


def surface_problems(session: ast.ClassDef) -> list[str]:
    """A public method other than ``send_control`` that takes a value, and dynamic access."""
    problems = []
    for item in methods(session):
        if item.name.startswith("_") or item.name == "send_control":
            continue
        arguments = item.args
        if (
            [argument.arg for argument in arguments.args] != ["self"]
            or arguments.posonlyargs
            or arguments.vararg
            or arguments.kwonlyargs
            or arguments.kwarg
        ):
            problems.append(f"{session.name}.{item.name} takes a value")
    for node in ast.walk(session):
        if isinstance(node, ast.Name) and node.id in DYNAMIC_ACCESS:
            problems.append(f"{session.name} line {node.lineno}: {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in DYNAMIC_ACCESS:
            problems.append(f"{session.name} line {node.lineno}: {node.attr}")
    return problems


def raw_send_findings(source: str, expected_writes: int) -> list[str]:
    """Everything in ``source`` that breaks the one-way-to-send rule (empty when nothing does)."""
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    sessions = session_classes_in(tree)
    writes = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr in WIRE_WRITES
    ]
    findings = []
    if len(writes) != expected_writes:
        lines = [node.lineno for node in writes]
        findings.append(f"{len(writes)} wire writes (lines {lines}), expected {expected_writes}")
    for node in writes:
        findings += [f"line {node.lineno}: {p}" for p in write_problems(node, parents, sessions)]
    for session in sessions:
        findings += surface_problems(session)
    return findings


# --- the sources ----------------------------------------------------------------------------------


def test_the_session_protocol_has_exactly_the_planned_members() -> None:
    members = {name for name in vars(StreamSession) if not name.startswith("_")}
    assert members == SESSION_MEMBERS
    assert {name for name in vars(StreamTransport) if not name.startswith("_")} == {
        "connect",
        "aclose",
    }


def test_send_control_takes_a_stream_control_and_nothing_else() -> None:
    hints = typing.get_type_hints(StreamSession.send_control)
    assert hints == {"control": StreamControl, "return": type(None)}
    assert list(inspect.signature(StreamSession.send_control).parameters) == ["self", "control"]


@pytest.mark.parametrize("label", sorted(SOURCES))
def test_no_session_names_a_method_that_sends_anything_but_a_control(label: str) -> None:
    classes = session_classes(SOURCES[label])
    assert classes, f"no session class found in {label}"
    for node in classes:
        offenders = [
            item.name
            for item in methods(node)
            if RAW_SEND.search(item.name) and item.name not in NOT_A_SEND
        ]
        assert offenders == [], f"{label}.{node.name} has {offenders}"


@pytest.mark.parametrize("label", sorted(SOURCES))
def test_every_send_control_takes_one_stream_control(label: str) -> None:
    for node in session_classes(SOURCES[label]):
        (send,) = [item for item in methods(node) if item.name == "send_control"]
        arguments = [argument.arg for argument in send.args.args]
        assert arguments == ["self", "control"], f"{label}.{node.name}"
        annotation = send.args.args[1].annotation
        assert isinstance(annotation, ast.Name), f"{label}.{node.name}"
        assert annotation.id == "StreamControl", f"{label}.{node.name}"
        assert not send.args.vararg
        assert not send.args.kwarg
        assert not send.args.kwonlyargs


@pytest.mark.parametrize("label", sorted(SOURCES))
def test_the_only_wire_write_is_the_encoded_control_in_send_control(label: str) -> None:
    source = SOURCES[label].read_text(encoding="utf-8")
    assert session_classes_in(ast.parse(source)), f"no session class found in {label}"
    assert raw_send_findings(source, EXPECTED_WIRE_WRITES[label]) == []


def library_keyword_values(source: str) -> dict[str, list[ast.expr]]:
    """The values of ``ping_interval`` and ``ping_timeout`` in every call of ``source``."""
    found: dict[str, list[ast.expr]] = {"ping_interval": [], "ping_timeout": []}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg in found:
                    found[keyword.arg].append(keyword.value)
    return found


def test_the_kraken_protocol_ping_is_the_library_keepalive_never_a_send() -> None:
    """Kraken plan KR4: the WebSocket protocol ping of a Kraken connection is the library's
    keepalive, configured once in ``connect`` from the checked target and the settings
    (``keepalive_interval_s``), with no pong deadline; it adds no wire write and no method (the
    checks above count them: mutation K4-3, a raw-send method, fails them)."""
    found = library_keyword_values(SOURCES["ws_transport"].read_text(encoding="utf-8"))
    (interval,) = found["ping_interval"]
    (timeout,) = found["ping_timeout"]
    assert isinstance(timeout, ast.Constant)
    assert timeout.value is None
    assert isinstance(interval, ast.Call)
    assert isinstance(interval.func, ast.Name)
    assert interval.func.id == "keepalive_interval_s"
    assert [ast.unparse(argument) for argument in interval.args] == ["target", "settings"]
    assert not interval.keywords


def test_the_seam_module_has_no_function_that_sends() -> None:
    tree = ast.parse(SOURCES["stream_seam"].read_text(encoding="utf-8"))
    functions = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }
    assert {name for name in functions if "send" in name.lower()} == {"send_control"}


# --- planted raw sends: each one is found ---------------------------------------------------------

SESSION_HEAD = """class S:
    async def send_control(self, control: StreamControl) -> None: ...
"""
PLANTED = [
    SESSION_HEAD + "    async def send_text(self, text: str) -> None: ...",
    SESSION_HEAD + "    async def _raw(self, data: bytes) -> None: ...",
    SESSION_HEAD + "    def write_frame(self, data: bytes) -> None: ...",
    SESSION_HEAD + "    async def ping(self) -> None: ...",
]


@pytest.mark.parametrize("source", PLANTED, ids=["send-text", "raw", "write-frame", "ping"])
def test_a_planted_raw_send_is_found(source: str, tmp_path: Path) -> None:
    planted = tmp_path / "planted.py"
    planted.write_text(source, encoding="utf-8")
    (node,) = session_classes(planted)
    assert [item.name for item in methods(node) if item.name not in NOT_A_SEND]
    assert all(RAW_SEND.search(item.name) for item in methods(node))


GOOD_SESSION = """
class Session:
    def __init__(self, connection: Connection) -> None:
        self._connection = connection
        self._payload = "x"

    async def receive(self) -> str:
        return await self._connection.recv()

    async def send_control(self, control: StreamControl) -> None:
        checked = require_control(control)
        await self._connection.send(encode_control(checked))

    async def close(self) -> None:
        await self._connection.close(1000)

    def abort(self) -> None:
        self._connection.transport.abort()
"""
SEND_LINE = "        await self._connection.send(encode_control(checked))\n"
CLOSE_LINE = "        await self._connection.close(1000)\n"
ADDED_METHOD = "    async def close(self) -> None:\n"


def planted(old: str, new: str) -> str:
    assert GOOD_SESSION.count(old) == 1
    return GOOD_SESSION.replace(old, new)


BEHAVIOUR_PLANTS = {
    # the review's RV-3: a raw send under a name that says nothing
    "put": (
        planted(
            ADDED_METHOD,
            "    async def put(self, text: str) -> None:\n"
            "        await self._connection.send(text)\n\n" + ADDED_METHOD,
        ),
        "outside send_control",
    ),
    "private-flush": (
        planted(
            ADDED_METHOD,
            "    async def _flush(self) -> None:\n"
            "        await self._connection.send(self._payload)\n\n" + ADDED_METHOD,
        ),
        "outside send_control",
    ),
    "raw-text-in-send-control": (
        planted(SEND_LINE, "        await self._connection.send(checked.params[0])\n"),
        "other than encode_control",
    ),
    "another-control": (
        planted(SEND_LINE, "        await self._connection.send(encode_control(self._last))\n"),
        "other than encode_control",
    ),
    "rebound-control": (
        planted(
            SEND_LINE,
            "        checked = self._payload\n"
            "        await self._connection.send(encode_control(checked))\n",
        ),
        "other than encode_control",
    ),
    "keyword": (
        planted(
            SEND_LINE, "        await self._connection.send(message=encode_control(checked))\n"
        ),
        "keywords",
    ),
    "alias": (
        planted(
            ADDED_METHOD,
            "    def _sink(self) -> object:\n"
            "        return self._connection.send\n\n" + ADDED_METHOD,
        ),
        "outside send_control",
    ),
    "transport-write": (
        planted(CLOSE_LINE, CLOSE_LINE + "        self._connection.transport.write(b'x')\n"),
        "outside send_control",
    ),
    "ping-payload": (
        planted(CLOSE_LINE, "        await self._connection.ping(self._payload)\n"),
        "outside send_control",
    ),
    "protocol-send-text": (
        planted(CLOSE_LINE, "        self._connection.protocol.send_text(b'x')\n"),
        "outside send_control",
    ),
    "inner-function": (
        planted(
            SEND_LINE,
            "        async def inner() -> None:\n"
            "            await self._connection.send(encode_control(checked))\n"
            "        await inner()\n",
        ),
        "outside send_control",
    ),
    "module-helper": (
        planted(SEND_LINE, "        await _out(self._connection, encode_control(checked))\n")
        + "\n\nasync def _out(connection: Connection, text: str) -> None:\n"
        "    await connection.send(text)\n",
        "outside send_control",
    ),
    "getattr": (
        planted(
            CLOSE_LINE, '        await getattr(self._connection, "se" + "nd")(self._payload)\n'
        ),
        "getattr",
    ),
    "public-value": (
        planted(
            ADDED_METHOD, "    def configure(self, depth: int) -> None: ...\n\n" + ADDED_METHOD
        ),
        "configure takes a value",
    ),
}


def test_the_good_session_passes_the_behavioural_check() -> None:
    assert raw_send_findings(GOOD_SESSION, 1) == []


@pytest.mark.parametrize("name", sorted(BEHAVIOUR_PLANTS))
def test_a_planted_raw_send_is_found_whatever_its_name(name: str) -> None:
    source, expected = BEHAVIOUR_PLANTS[name]
    findings = raw_send_findings(source, 1)
    assert any(expected in finding for finding in findings), findings
