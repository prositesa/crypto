"""There is still no raw-send method on the stream seam (multi-venue plan MV5, mutation M5-3).

PING arrived with MV5 as a CONTROL MESSAGE (``StreamControl(ControlMethod.PING, ...)``, encoded per
dialect by ``encode_control``), not as a way to put text of the caller's choosing on the wire. A
session therefore still has one way to send: ``send_control(StreamControl)``. These checks read
the source of the seam, of the WebSocket implementation and of the contract fake, so a method that
sends text, bytes or a frame, added to any of them, fails here. The sources are found through the
modules that are imported (``__file__`` or the import spec), so a scratch copy of ``src`` on
``PYTHONPATH`` is the copy that is read.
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


def session_classes(path: Path) -> list[ast.ClassDef]:
    """The classes of ``path`` that are sessions: they define ``send_control``."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and any(
            isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) and item.name == "send_control"
            for item in node.body
        )
    ]


def methods(node: ast.ClassDef) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    return [item for item in node.body if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)]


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


def test_the_seam_module_has_no_function_that_sends() -> None:
    tree = ast.parse(SOURCES["stream_seam"].read_text(encoding="utf-8"))
    functions = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }
    assert {name for name in functions if "send" in name.lower()} == {"send_control"}


PLANTED = [
    "class S:\n    async def send_control(self, control: StreamControl) -> None: ...\n"
    "    async def send_text(self, text: str) -> None: ...\n",
    "class S:\n    async def send_control(self, control: StreamControl) -> None: ...\n"
    "    async def _raw(self, data: bytes) -> None: ...\n",
    "class S:\n    async def send_control(self, control: StreamControl) -> None: ...\n"
    "    def write_frame(self, data: bytes) -> None: ...\n",
    "class S:\n    async def send_control(self, control: StreamControl) -> None: ...\n"
    "    async def ping(self) -> None: ...\n",
]


@pytest.mark.parametrize("source", PLANTED, ids=["send-text", "raw", "write-frame", "ping"])
def test_a_planted_raw_send_is_found(source: str, tmp_path: Path) -> None:
    planted = tmp_path / "planted.py"
    planted.write_text(source, encoding="utf-8")
    (node,) = session_classes(planted)
    assert [item.name for item in methods(node) if item.name not in NOT_A_SEND]
    assert all(RAW_SEND.search(item.name) for item in methods(node))
