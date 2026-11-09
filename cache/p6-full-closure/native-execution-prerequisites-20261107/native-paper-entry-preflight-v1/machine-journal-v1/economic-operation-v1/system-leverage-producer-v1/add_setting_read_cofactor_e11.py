import ast
import hashlib
import json
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent
p = W / "src/trader/risk/engine.py"
before = p.read_bytes()
(Q / "ORIGINAL_RiskEngine_before_setting_read.py").write_bytes(before)
text = before.decode("utf-8")
tree = ast.parse(text)
engine = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "RiskEngine")
anchor = next(node for node in engine.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "prepare_paper_entry")
lines = text.splitlines(keepends=True)
position = sum(len(line) for line in lines[:anchor.end_lineno])
method = '''

    async def read_paper_setting_inputs(
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> "PaperSettingInputs":
        """Read current H5 DATA; never evaluate, reserve or approve a setting/entry."""
        operation, code, namespace, closure, contents = _NATIVE_PAPER_SETTING_READ_ROLE
        if (
            operation is not _native_paper_setting_read_definition
            or operation.__code__ is not code
            or operation.__globals__ is not namespace
            or namespace.get("_native_paper_setting_read_definition") is not operation
            or operation.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            )
        ):
            raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED")
        operation(self)
        return await _read_native_paper_setting_inputs(self, intent, deadline_ns=deadline_ns)
'''
assert "read_paper_setting_inputs" not in text
text = text[:position] + method + text[position:]
addition = '''

# Read-only setting DATA completion; no ENTRY/SYSTEM issuer is created here.
import asyncio as _setting_asyncio  # noqa: E402 - additive defining completion
from copyreg import _slotnames as _setting_slotnames  # noqa: E402 - defining metadata
from types import FunctionType as _SettingFunctionType  # noqa: E402 - defining metadata

from trader.risk.paper_prepared import (  # noqa: E402 - original completion already loaded
    _ENGINE_METADATA_CHECK as _setting_engine_check,
)
from trader.risk.paper_prepared import (  # noqa: E402 - original completion already loaded
    _runtime_capture as _setting_runtime_capture,
)


@dataclass(frozen=True, slots=True)
class PaperSettingInputs:
    """Detached coherent H5 inputs; constructing/copying these DATA grants nothing."""

    request_hash: str
    expected: AdmissionStamp
    inputs: RiskInputs
    limits: RiskLimitSet


async def _read_native_paper_setting_inputs(
    engine: RiskEngine, intent: TradeIntent, *, deadline_ns: int
) -> PaperSettingInputs:
    _native_paper_setting_read_definition(engine)
    original = _model(TradeIntent, intent)
    if original.book is not RiskBook.PAPER or original.action not in ENTRY_ACTIONS:
        raise InvalidCommit("PAPER_SETTINGS_PAPER_ENTRY_DATA_REQUIRED")
    repository, source = engine._repository, engine._source
    if type(repository) is not NativePaperRiskRepository:
        raise InvalidCommit("PAPER_SETTINGS_ACTUAL_NATIVE_REPOSITORY_REQUIRED")
    runtime, metadata, _storage, clock, wait, _pins, publisher, configuration = (
        _setting_runtime_capture(repository)
    )
    task = _setting_asyncio.current_task()
    now = clock.monotonic_ns()
    if (
        task is None
        or type(deadline_ns) is not int
        or type(wait) is not int
        or wait <= 0
        or now >= deadline_ns
    ):
        raise InvalidCommit("PAPER_SETTINGS_INPUT_OBSERVATION_REFUSED")
    deadline = min(deadline_ns, now + wait * 1_000_000)
    root, expected = _stamp(repository, RiskBook.PAPER)
    async with _setting_asyncio.timeout((deadline - now) / 1_000_000_000):
        packet = await source.collect(_model(TradeIntent, original), _copied_stamp(expected))
    _native_paper_setting_read_definition(engine)
    metadata.check()
    end = clock.monotonic_ns()
    if (
        _setting_asyncio.current_task() is not task
        or engine._repository is not repository
        or engine._source is not source
        or repository._capture_root() is not root  # noqa: SLF001 - original pointer only
        or repository._publisher is not publisher  # noqa: SLF001 - actual native owner
        or runtime._configuration_load is not configuration  # noqa: SLF001 - retained original load
        or end < now
        or end >= deadline
    ):
        raise InvalidCommit("PAPER_SETTINGS_INPUT_READ_CHANGED")
    _bind(packet, content_hash(original), expected, RiskBook.PAPER)
    if packet.limits is None:
        raise InvalidCommit("PAPER_SETTINGS_CURRENT_LIMITS_UNAVAILABLE")
    return PaperSettingInputs(
        content_hash(original), _copied_stamp(expected),
        _model(RiskInputs, packet.inputs), _model(RiskLimitSet, packet.limits),
    )


def _complete_native_paper_setting_read():
    namespace = globals()
    kind = RiskEngine
    method = vars(kind)["read_paper_setting_inputs"]
    method_code = method.__code__
    method_globals = method.__globals__
    reading = PaperSettingInputs
    _setting_slotnames(reading)
    reading_layout = tuple(vars(reading).items())
    reading_mro = reading.__mro__
    reading_functions = tuple(
        (value, value.__code__, value.__globals__)
        for _name, value in reading_layout if type(value) is _SettingFunctionType
    )
    operations = tuple(
        (name, namespace[name], namespace[name].__code__, namespace[name].__globals__)
        for name in (
            "_read_native_paper_setting_inputs", "_model", "_stamp", "_copied_stamp", "_bind",
            "_setting_engine_check", "_setting_runtime_capture",
        )
    )

    def definition(engine):
        if (
            namespace.get("RiskEngine") is not kind
            or type(engine) is not kind
            or vars(kind).get("read_paper_setting_inputs") is not method
            or method.__code__ is not method_code
            or method.__globals__ is not method_globals
            or namespace.get("PaperSettingInputs") is not reading
            or reading.__mro__ != reading_mro
            or tuple(vars(reading)) != tuple(name for name, _value in reading_layout)
            or any(vars(reading).get(name) is not value for name, value in reading_layout)
            or any(
                operation.__code__ is not code or operation.__globals__ is not original_globals
                for operation, code, original_globals in reading_functions
            )
            or any(
                namespace.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not original_globals
                for name, operation, code, original_globals in operations
            )
        ):
            raise InvalidCommit("PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED")
        _setting_engine_check(_NATIVE_PAPER_ENTRY_PREPARATION, engine)
        return method

    return definition


_native_paper_setting_read_definition = _complete_native_paper_setting_read()
_NATIVE_PAPER_SETTING_READ_ROLE = (
    _native_paper_setting_read_definition,
    _native_paper_setting_read_definition.__code__,
    _native_paper_setting_read_definition.__globals__,
    _native_paper_setting_read_definition.__closure__,
    tuple(cell.cell_contents for cell in _native_paper_setting_read_definition.__closure__ or ()),
)
del _complete_native_paper_setting_read
'''
p.write_text(text + addition, encoding="utf-8", newline="\n")
proof = {"status": "ADDITIVE_INPUT_READ_SOURCE_WIP", "claim": "741292c8bd79b734003e47f89fff07dcce6f81f9",
         "before_sha256": hashlib.sha256(before).hexdigest(), "native": 0}
(Q / "SETTING_READ_BEFORE.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof, indent=2))
