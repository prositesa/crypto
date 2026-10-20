"""Cache-only source transformation. Never imports application modules."""

import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BEFORE = HERE / "before/src/trader/admin/ctl/virtual_account.py"
DEST = HERE / "candidate/src/trader/admin/ctl/virtual_account.py"
source = BEFORE.read_text(encoding="utf-8")
assert hashlib.sha256(BEFORE.read_bytes()).hexdigest() == (
    "cc8f40951fb079cf381cf786ee890ce532e9e924a90f7c59457900f2429d0574"
)


def replace(old: str, new: str) -> None:
    global source
    assert source.count(old) == 1, (old[:100], source.count(old))
    source = source.replace(old, new, 1)


replace(
    "import trader.risk.paper_config as _paper_config_module\n",
    "import trader.risk.paper_config as _paper_config_module\n"
    "import trader.risk.paper_guard as _paper_guard_module\n"
    "import trader_domain.guard_wire as _guard_wire_module\n"
    "import trader_domain.risk_ceilings as _risk_ceilings_module\n"
    "import trader_domain.risk_inputs as _risk_inputs_module\n"
    "import trader_domain.risk_records as _risk_records_module\n"
    "import trader_domain.canonical_json as _canonical_json_module\n",
)
replace(
    "from trader.risk.virtual_account import (\n",
    "from trader.risk.paper_guard import (\n"
    "    PaperGuardAvailability,\n"
    "    PaperGuardInitialStatus,\n"
    "    PaperGuardOwner,\n"
    "    PaperGuardProfile,\n"
    "    PaperGuardUnavailable,\n"
    "    PaperGuardView,\n"
    "    _GUARD_DISPATCH_NATIVE,\n"
    "    _NativePaperGuardLoad,\n"
    "    _build_initial_profile,\n"
    "    _make_native_guard_composition,\n"
    ")\n"
    "from trader.risk.virtual_account import (\n",
)
replace(
    "    def configuration_view(self) -> PaperConfigView | None:\n"
    "        \"\"\"Capture current root state without a new loader or clock observation.\"\"\"\n"
    "        owner = self.configuration\n"
    "        return None if owner is None else owner.capture()\n",
    "    def configuration_view(self) -> PaperConfigView | None:\n"
    "        \"\"\"Capture current root state without a new loader or clock observation.\"\"\"\n"
    "        owner = self.configuration\n"
    "        return None if owner is None else owner.capture()\n\n"
    "    @property\n"
    "    def guard(self) -> PaperGuardOwner | None:\n"
    "        return self.clock_bundle.repository.paper_guard(self.genesis.book)\n\n"
    "    @property\n"
    "    def guard_view(self) -> PaperGuardView | None:\n"
    "        owner = self.guard\n"
    "        return None if owner is None else owner.capture()\n",
)

# Finite literal dependency names are generated from pinned, unexecuted source.
core = HERE.parent / "next-guard-source-core-v1/candidate/src/trader/risk/paper_guard.py"
core_source = core.read_text(encoding="utf-8")
core_ast = ast.parse(core_source)
record_names = [
    n.name
    for n in core_ast.body
    if isinstance(n, ast.ClassDef)
    and any(isinstance(x, ast.AnnAssign) for x in n.body)
    and n.name not in ("_GuardSlot", "_GuardMap")
]
wire_names = (
    "BandToleranceRule", "LiquidityLimits", "CeilingView", "VenueSteps", "GlobalSteps",
    "StepsPending", "B3Steps", "PositionFact", "CanaryFacts", "VenueGuardFacts", "GuardFacts",
)
ceiling_names = (
    "PaperPool", "PaperPosition", "PaperPendingEntry", "PaperVenueAccount", "PaperAccount",
    "PaperSteps", "_PaperAmounts", "FenceLeg", "FenceRiskCase", "FenceRiskResult",
    "FenceFundingCase", "FenceFundingResult",
)
records = (
    [("_paper_guard_module", n) for n in record_names]
    + [("_guard_wire_module", n) for n in wire_names]
    + [("_risk_ceilings_module", n) for n in ceiling_names]
)
private_records = {
    name: "_GuardNative" + name.removeprefix("_")
    for module, name in records
    if module == "_paper_guard_module" and name.startswith("_")
}
replace(
    "    _NativeIdentityLink,\n",
    "    _ConfigActive,\n    _ConfigUnavailable,\n    _NativeIdentityLink,\n",
)
replace(
    "from trader.risk.paper_guard import (\n",
    "from trader.risk.paper_guard import (\n"
    + "".join(f"    {name} as {alias},\n" for name, alias in private_records.items()),
)
replace(
    "from trader_domain.risk_intent import RiskBook\n",
    "from trader_domain.risk_ceilings import _PaperAmounts\n"
    "from trader_domain.risk_inputs import _Input as _GuardInput\n"
    "from trader_domain.risk_intent import RiskBook\n",
)
enum_rows = (
    ("_guard_wire_module", "CeilingKey"), ("_guard_wire_module", "MarginMode"),
    ("_guard_wire_module", "PermissionState"), ("_guard_wire_module", "VenueSwitchState"),
    ("_risk_inputs_module", "GuardSource"), ("_risk_inputs_module", "CanarySource"),
    ("_risk_inputs_module", "CanaryOtherVenues"),
    ("_paper_guard_module", "PaperGuardAvailability"),
    ("_paper_guard_module", "PaperGuardUnavailableReason"),
    ("_paper_guard_module", "PaperGuardInitialStatus"),
    ("_paper_guard_module", "PaperGuardCloseReason"),
    ("_paper_guard_module", "PaperGuardReloadStatus"),
)
record_literal = "\n".join(
    f"    {private_records[name] if module == '_paper_guard_module' and name in private_records else '_PaperAmounts' if name == '_PaperAmounts' else f'{module}.{name}'},"
    for module, name in records
)
enum_literal = "\n".join(f"    {module}.{name}," for module, name in enum_rows)
guard_tables = f'''
_GUARD_RECORD_KINDS = (
{record_literal}
)
_GUARD_ENUM_KINDS = (
{enum_literal}
)
_GUARD_METHOD_NAMES = (
    *tuple(
        (kind, ("__init__", "__slots__", *kind.__dict__["__slots__"]))
        for kind in _GUARD_RECORD_KINDS
    ),
    *tuple((kind, ()) for kind in _GUARD_ENUM_KINDS),
    (
        PaperGuardOwner,
        (
            "__init__", "__dict__", "_registered_in", "_register_native", "capture",
            "ceilings", "facts", "close", "reload", "_prepare", "_historical_result",
            "_retire", "_activate_initial_native", "_publish_initial",
        ),
    ),
    (
        _risk_inputs_module.GuardOrigin,
        ("__init__", "model_config", "__pydantic_fields__", "__pydantic_validator__",
         "__pydantic_core_schema__", "__pydantic_decorators__"),
    ),
    (_GuardInput, ("model_config",)),
)
'''
replace("_NATIVE_METHOD_NAMES = (\n", guard_tables + "\n_NATIVE_METHOD_NAMES = (\n    *_GUARD_METHOD_NAMES,\n")
replace(
    ") + (\n    (ContractFamily, \"value\",",
    ") + tuple(\n"
    "    (kind, name, kind.__dict__.get(name, _NATIVE_ABSENT))\n"
    "    for kind in _GUARD_ENUM_KINDS\n"
    "    for name in (\"value\", \"__hash__\", \"__eq__\")\n"
    ") + tuple(\n"
    "    (kind, name, kind.__dict__.get(name, _NATIVE_ABSENT))\n"
    "    for kind in (_risk_inputs_module.GuardOrigin, _GuardInput)\n"
    "    for name in (\"model_validate\", \"__init__\", \"book\", \"source\",\n"
    "                 \"virtual_account_hash\", \"canary_source\", \"canary_other_venues\")\n"
    ") + (\n    (ContractFamily, \"value\",",
)

def function_dependencies(path: Path, roots: tuple[str, ...]) -> tuple[str, ...]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    todo, found = list(roots), set()
    while todo:
        name = todo.pop()
        if name in found or name not in functions:
            continue
        found.add(name)
        todo.extend(n.id for n in ast.walk(functions[name]) if isinstance(n, ast.Name))
    return tuple(sorted(found))

ceil_functions = function_dependencies(
    ROOT / "src/trader_domain/risk_ceilings.py", ("paper_guard_snapshot",)
)
core_names = tuple(dict.fromkeys((
    "PaperGuardOwner", "_GUARD_DISPATCH_NATIVE", "_HISTORICAL_COPIES_NATIVE",
    "_build_initial_profile", "_make_profile_builder", "_make_retained_copier",
    "_make_typed_copier", "_make_native_guard_composition", "_native_composition_descriptor",
    "_checked_composition", "_checked_load", "_binding_current", "_native_validate",
    "_core_current", "_capture_core_guards", "_record", "_state", "_current_reason",
    "_prepare_guard_activation", "_copy_guard_activation_payload", "_copy_guard_activation",
    "_copy_guard_view", "_READ_BRACKET", "_PAPER_GUARD_SNAPSHOT", "_LOAD_FIELDS",
    "_LOAD_DESCRIPTORS", "_RAW_COPY", "_COPY_DECIMAL", "_LEAF_COPY",
    "PaperRiskSelection", "copy_paper_risk_selection", "SystemClock",
    "PaperAccount", "PaperSteps", "paper_guard_snapshot", "GuardOrigin", "content_hash",
    "ContractFamily", "RiskBook", "VenueId", "Decimal", "MappingProxyType",
    *record_names,
)))
extra_globals = (
    ("_paper_guard_module", core_names),
    ("_guard_wire_module", (*wire_names, "CeilingKey", "MarginMode", "PermissionState",
                            "VenueSwitchState", "_BAND_MIN_BPS", "_BAND_MIN_TICKS")),
    ("_risk_ceilings_module", (*ceiling_names, *ceil_functions, "CeilingView", "CeilingKey",
                               "GuardFacts", "VenueGuardFacts", "GuardOrigin", "GuardSource",
                               "CanarySource", "CanaryOtherVenues", "RiskBook", "VenueId",
                               "Decimal", "MappingProxyType")),
    ("_risk_inputs_module", ("GuardOrigin", "_Input", "GuardSource", "CanarySource",
                             "CanaryOtherVenues", "RiskBook", "BaseModel", "_label")),
    ("_risk_records_module", ("content_hash", "plain", "canonical_sha256", "_plain_object",
                              "Decimal", "Enum", "BaseModel", "Mapping", "Sequence")),
    ("_canonical_json_module", ("canonical_sha256", "canonical_bytes", "_plain", "_scalar",
                                "_decimal", "_text", "Decimal", "Mapping")),
)
global_literal = "\n".join(
    f"    ({module}.__dict__, {names!r})," for module, names in extra_globals
)
replace("_NATIVE_GLOBAL_NAMES = (\n", "_NATIVE_GLOBAL_NAMES = (\n" + global_literal + "\n")

replace(
    "class _NativeClockGraph:\n",
    "def _fixed_guard_owner(bundle: BinanceClockBundle, book: RiskBook) -> PaperGuardOwner:\n"
    "    owner = bundle.repository._paper_guards[book]  # noqa: SLF001 - fixed native owner registry\n"
    "    if type(owner) is not PaperGuardOwner:\n"
    "        raise PaperGuardUnavailable(\"native guard owner was replaced\")\n"
    "    return owner\n\n\n"
    "class _NativeClockGraph:\n",
)
replace(
    "        self.configuration_owner = configuration_owner\n",
    "        self.configuration_owner = configuration_owner\n"
    "        guard_owner = _fixed_guard_owner(bundle, book)\n"
    "        self.guard_owner = guard_owner\n",
)
replace(
    "            (configuration_owner, \"_dispatch\", _OWNER_DISPATCH_NATIVE),\n",
    "            (configuration_owner, \"_dispatch\", _OWNER_DISPATCH_NATIVE),\n"
    "            (guard_owner, \"_repository\", bundle.repository),\n"
    "            (guard_owner, \"_book\", book),\n"
    "            (guard_owner, \"_dispatch\", _GUARD_DISPATCH_NATIVE),\n",
)
replace("            configuration_owner,\n            bundle,\n", "            configuration_owner,\n            guard_owner,\n            bundle,\n")
replace("    _NativeClockGraph: (\"configuration_owner\",),\n", "    _NativeClockGraph: (\"configuration_owner\", \"guard_owner\"),\n")
replace(
    "    BinanceClockBundle: (\n",
    "    PaperGuardOwner: (\n"
    "        \"_repository\", \"_book\", \"_shells\", \"_core_guards\",\n"
    "        \"_control_guards\", \"_core_check\", \"_dispatch\",\n"
    "    ),\n"
    "    BinanceClockBundle: (\n",
)
replace("        \"_paper_configurations\",\n", "        \"_paper_configurations\",\n        \"_paper_guards\",\n")

replace(
    "_COPY_BOOTSTRAP_NATIVE = _copy_bootstrap\n",
    "_REGISTER_GUARD_NATIVE = PaperGuardOwner._register_native  # noqa: SLF001 - original native operation\n"
    "_ACTIVATE_GUARD_NATIVE = PaperGuardOwner._activate_initial_native  # noqa: SLF001 - original native operation\n"
    "_CAPTURE_GUARD_NATIVE = PaperGuardOwner.capture\n"
    "_BUILD_GUARD_PROFILE_NATIVE = _build_initial_profile\n"
    "_COPY_BOOTSTRAP_NATIVE = _copy_bootstrap\n",
)
replace(
    "class _NativePaperConfiguration:\n",
    '''def _validate_guard_links(
    source: "_NativePaperConfiguration", binding: _NativePaperGuardLoad
) -> None:
    graph = source.graph
    if graph is None:
        raise PaperGuardUnavailable("native guard graph is incomplete")
    expected_links = graph.links
    if (
        type(binding.identity_links) is not tuple
        or len(binding.identity_links) != len(expected_links) + 5
        or any(
            a is not b
            for a, b in zip(binding.identity_links[:len(expected_links)], expected_links, strict=True)
        )
    ):
        raise PaperGuardUnavailable("native guard cutset changed")
    storage = _native_storage(source)
    suffix = (
        (storage.storage, "_guard_profile", source._guard_profile),
        (storage.storage, "_guard_binding_record", _NATIVE_ABSENT),
        (storage.storage, "validate_guard", _NATIVE_ABSENT),
        (storage.kind.__dict__, "_guard_binding", _NATIVE_ABSENT),
        (storage.kind.__dict__, "_guard_profile", _NATIVE_ABSENT),
    )
    for link, (owner, name, expected) in zip(binding.identity_links[-5:], suffix, strict=True):
        if (
            type(link) is not _NativeIdentityLink or link.storage is not owner
            or type(link.name) is not str or link.name != name or link.expected is not expected
        ):
            raise PaperGuardUnavailable("native guard cutset fields changed")
    for link in binding.identity_links:
        if link.storage.get(link.name, _NATIVE_ABSENT) is not link.expected:
            raise PaperGuardUnavailable("native guard source link changed")


_VALIDATE_GUARD_LINKS_NATIVE = _validate_guard_links


def _hold_guard_operation[**P, R](operation: Callable[P, R]) -> Callable[P, R]:
'''
    "    \"\"\"Run the held pre-callback guard before reading any native source field.\"\"\"\n"
    "    check = _original_native_functions\n\n"
    "    def held(*args: P.args, **kwargs: P.kwargs) -> R:\n"
    "        check()\n"
    "        return operation(*args, **kwargs)\n\n"
    "    return held\n\n\n"
    "class _NativePaperConfiguration:\n",
)
replace(
    "        self._binding: _NativePaperConfigLoad | None = None\n",
    "        self._binding: _NativePaperConfigLoad | None = None\n"
    "        self._guard_binding: _NativePaperGuardLoad | None = None\n"
    "        self._guard_profile: PaperGuardProfile | None = None\n",
)

new_methods = '''
    @_hold_guard_operation
    def _guard_binding_record(self) -> _NativePaperGuardLoad:
        check = _original_native_functions
        validate_configuration = _NATIVE_COMPOSITION.validate
        build_profile = _BUILD_GUARD_PROFILE_NATIVE
        validate_guard = _NATIVE_GUARD_COMPOSITION.validate
        if self._guard_binding is not None or self._guard_profile is not None:
            raise PaperGuardUnavailable("native guard binding is one-shot")
        configuration_load = self._binding
        if configuration_load is None or self.bundle is None or self.graph is None:
            raise PaperGuardUnavailable("native guard needs its original configuration")
        validate_configuration(self, configuration_load)
        root = self.bundle.repository._capture_root()  # noqa: SLF001 - original owned genesis
        virtual = root.books[self.book].virtual
        if (
            type(virtual) is not _OwnedVirtual or virtual.receipt is not self.genesis
            or root.head != virtual.receipt.after.audit_head
            or root.books[self.book].revision != virtual.receipt.after.revision
        ):
            raise PaperGuardUnavailable("native guard genesis association changed")
        configuration = virtual.configuration
        activation = None
        profile = None
        clock = self.bundle._clock  # noqa: SLF001 - original native clock
        if type(clock) is SystemClock:
            if (
                type(configuration) is not _ConfigActive
                or configuration.registration is not configuration_load
            ):
                raise PaperGuardUnavailable("native guard needs its private active configuration")
            activation = configuration.activation
            profile = build_profile(self.risk_selection, self.book, clock)
            check()
            validate_configuration(self, configuration_load)
            check()
            if self.bundle.repository._capture_root() is not root:  # noqa: SLF001 - same initial predecessor
                raise PaperGuardUnavailable("native guard profile predecessor changed")
        elif (
            type(configuration) is not _ConfigUnavailable
            or configuration.registration is not configuration_load
            or configuration.reason is not _paper_domain_module.PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
        ):
            raise PaperGuardUnavailable("unsupported guard clock needs original unavailable configuration")
        self._guard_profile = profile
        guard = _native_storage(self)
        methods = ("_guard_binding_record", "validate_guard")
        if any(name in guard.storage for name in methods):
            raise PaperGuardUnavailable("native guard method shadowed")
        links = (
            *self.graph.links,
            _NativeIdentityLink(storage=guard.storage, name="_guard_profile", expected=profile),
            *tuple(
                _NativeIdentityLink(storage=guard.storage, name=name, expected=_NATIVE_ABSENT)
                for name in methods
            ),
            *tuple(
                _NativeIdentityLink(
                    storage=guard.kind.__dict__, name=name,
                    expected=guard.kind.__dict__.get(name, _NATIVE_ABSENT),
                )
                for name in ("_guard_binding", "_guard_profile")
            ),
        )
        binding = _NativePaperGuardLoad(
            composition=_NATIVE_GUARD_COMPOSITION,
            producer=self, invocation=self.invocation, terminal=self.terminal,
            configuration_load=configuration_load, configuration_activation=activation,
            genesis=virtual.receipt, risk_selection=self.risk_selection, profile=profile,
            clock=clock, validate=self.validate_guard, identity_links=links,
            identity_storages=self.graph.storages,
        )
        self._guard_binding = binding
        validate_guard(self, binding)
        return binding

    @_hold_guard_operation
    def validate_guard(self, binding: _NativePaperGuardLoad | None = None) -> None:
        check = _original_native_functions
        validate_configuration = _NATIVE_COMPOSITION.validate
        validate_links = _VALIDATE_GUARD_LINKS_NATIVE
        configuration_load = self._binding
        if configuration_load is None or self.bundle is None or self.graph is None:
            raise PaperGuardUnavailable("native guard configuration is incomplete")
        validate_configuration(self, configuration_load)
        check()
        if binding is None:
            return
        if type(binding) is not _NativePaperGuardLoad or binding is not self._guard_binding:
            raise PaperGuardUnavailable("native guard binding is not original")
        validator = binding.validate
        if (
            type(validator) is not MethodType
            or binding.composition is not _NATIVE_GUARD_COMPOSITION
            or binding.producer is not self
            or binding.invocation is not self.invocation
            or binding.terminal is not self.terminal
            or binding.configuration_load is not configuration_load
            or binding.genesis is not self.genesis
            or binding.risk_selection is not self.risk_selection
            or binding.profile is not self._guard_profile
            or binding.clock is not self.bundle._clock  # noqa: SLF001 - original native clock
            or binding.identity_storages is not self.graph.storages
            or validator.__self__ is not self
            or validator.__func__ is not _NativePaperConfiguration.__dict__["validate_guard"]
        ):
            raise PaperGuardUnavailable("native guard binding fields changed")
        validate_links(self, binding)
        root = self.bundle.repository._capture_root()  # noqa: SLF001 - original private state
        virtual = root.books[self.book].virtual
        if (
            type(virtual) is not _OwnedVirtual or virtual.receipt is not self.genesis
            or root.head != virtual.receipt.after.audit_head
            or root.books[self.book].revision != virtual.receipt.after.revision
        ):
            raise PaperGuardUnavailable("native guard private genesis changed")
        configuration = virtual.configuration
        if type(binding.clock) is SystemClock:
            if (
                type(configuration) is not _ConfigActive
                or configuration.registration is not configuration_load
                or binding.configuration_activation is not configuration.activation
                or type(binding.profile) is not PaperGuardProfile
            ):
                raise PaperGuardUnavailable("native guard private configuration changed")
        elif (
            type(configuration) is not _ConfigUnavailable
            or configuration.registration is not configuration_load
            or configuration.reason is not _paper_domain_module.PaperConfigUnavailableReason.UNSUPPORTED_CLOCK
            or binding.configuration_activation is not None
            or binding.profile is not None
        ):
            raise PaperGuardUnavailable("native unsupported guard association changed")

'''
replace("    def finish(self) -> None:\n", new_methods + "    def finish(self) -> None:\n")
replace(
    "_FINISH_PAPER_NATIVE = _make_native_finalizer(\n",
    "_NATIVE_GUARD_COMPOSITION = _make_native_guard_composition(\n"
    "    _NativePaperConfiguration, _NativePaperConfiguration.__dict__[\"validate_guard\"]\n"
    ")\n"
    "_BIND_GUARD_NATIVE = _NativePaperConfiguration._guard_binding_record  # noqa: SLF001 - original native operation\n\n\n"
    "_FINISH_PAPER_NATIVE = _make_native_finalizer(\n",
)
replace(
    "                \"finish\",\n            ),\n",
    "                \"finish\",\n                \"_guard_binding_record\",\n                \"validate_guard\",\n            ),\n",
)
replace(
    "(\"configuration_owner\", \"__dict__\")\n",
    "(\"configuration_owner\", \"guard_owner\", \"__dict__\")\n",
)
replace(
    "else (\"alive\", \"stage\", \"risk_selection\")\n",
    "else (\"alive\", \"stage\", \"risk_selection\", \"_guard_binding\", \"_guard_profile\")\n",
)
local_names = (
    "_fixed_guard_owner", "_hold_guard_operation", "_NATIVE_GUARD_COMPOSITION",
    "_validate_guard_links", "_VALIDATE_GUARD_LINKS_NATIVE",
    "_BIND_GUARD_NATIVE", "_REGISTER_GUARD_NATIVE", "_ACTIVATE_GUARD_NATIVE",
    "_CAPTURE_GUARD_NATIVE", "_BUILD_GUARD_PROFILE_NATIVE", "_GUARD_DISPATCH_NATIVE",
    "_GUARD_RECORD_KINDS", "_GUARD_ENUM_KINDS", "_GUARD_METHOD_NAMES",
    "PaperGuardOwner", "PaperGuardProfile", "PaperGuardView", "PaperGuardAvailability",
    "PaperGuardInitialStatus", "PaperGuardUnavailable", "_NativePaperGuardLoad",
    "_build_initial_profile", "_make_native_guard_composition", "_paper_guard_module",
    "_guard_wire_module", "_risk_ceilings_module", "_risk_inputs_module",
    "_risk_records_module", "_canonical_json_module",
)
replace(
    "_LOCAL_FUNCTIONS = (\n",
    "_LOCAL_FUNCTIONS = (\n" + "".join(f"    ({name!r}, {name}),\n" for name in local_names),
)
replace(
    "    bind_finalizer = _FINISH_PAPER_NATIVE\n",
    "    bind_finalizer = _FINISH_PAPER_NATIVE\n"
    "    register_guard, activate_guard = _REGISTER_GUARD_NATIVE, _ACTIVATE_GUARD_NATIVE\n"
    "    capture_guard, bind_guard = _CAPTURE_GUARD_NATIVE, _BIND_GUARD_NATIVE\n"
    "    validate_guard = _NATIVE_GUARD_COMPOSITION.validate\n",
)
replace(
    "        return VirtualAccountRuntime(clock_bundle=bundle, account=account, genesis=result.receipt)\n",
    "        guard_owner = graph.guard_owner\n"
    "        if guard_owner is not bundle.repository._paper_guards[book]:  # noqa: SLF001 - same fixed owner\n"
    "            raise PaperGuardUnavailable(\"native guard owner association changed\")\n"
    "        guard_binding = bind_guard(source)\n"
    "        register_guard(guard_owner, guard_binding)\n"
    "        validate_guard(source, guard_binding)\n"
    "        guard_result = activate_guard(guard_owner)\n"
    "        validate_guard(source, guard_binding)\n"
    "        if type(clock) is SystemClock:\n"
    "            root = bundle.repository._capture_root()  # noqa: SLF001 - actual owned guard state\n"
    "            virtual = root.books[book].virtual\n"
    "            if (\n"
    "                type(virtual) is not _OwnedVirtual\n"
    "                or type(virtual.guard) is not _paper_guard_module._GuardActive\n"
    "                or virtual.guard.registration is not guard_binding\n"
    "                or guard_result.status not in (PaperGuardInitialStatus.INSTALLED, PaperGuardInitialStatus.ORIGINAL_DUPLICATE)\n"
    "                or capture_guard(guard_owner).availability is not PaperGuardAvailability.ACTIVE\n"
    "            ):\n"
    "                raise PaperGuardUnavailable(\"native guard activation unavailable\")\n"
    "        return VirtualAccountRuntime(clock_bundle=bundle, account=account, genesis=result.receipt)\n",
)
replace(
    "    This makes no current fee-tier, full RiskConfiguration, guard or ENTRY claim.\n",
    "    This retains one initial local guard profile, with no fee-tier,\n"
    "    full RiskConfiguration or ENTRY claim.\n",
)

source = source.replace("_paper_guard_module._GuardActive", private_records["_GuardActive"])
# Preserve the original import meaning while putting the new imports in lexical order.
imports = ast.parse(source).body
plain_imports = [node for node in imports if isinstance(node, ast.Import)]
lines = source.splitlines(keepends=True)
start, end = plain_imports[1].lineno - 1, plain_imports[-1].end_lineno
lines[start:end] = sorted(lines[start:end])
source = "".join(lines)

ast.parse(source)
DEST.parent.mkdir(parents=True, exist_ok=True)
if DEST.exists():
    previous = HERE / "draft-before-regeneration.py"
    if not previous.exists():
        previous.write_bytes(DEST.read_bytes())
DEST.write_text(source, encoding="utf-8", newline="\n")
assert hashlib.sha256((ROOT / "src/trader/admin/ctl/virtual_account.py").read_bytes()).hexdigest() == (
    "cc8f40951fb079cf381cf786ee890ce532e9e924a90f7c59457900f2429d0574"
)
manifest = {
    "status": "CACHE_ONLY_FIRST_DRAFT_NOT_FROZEN_NOT_ADOPTABLE",
    "candidate": str(DEST), "sha256": hashlib.sha256(DEST.read_bytes()).hexdigest(),
    "bytes": DEST.stat().st_size,
    "coreDraftSha256": hashlib.sha256(core.read_bytes()).hexdigest(),
    "dependencyNames": {module: names for module, names in extra_globals},
    "recordNames": records, "oldActualNativeUnchanged": True,
    "checks": {"ast": "PASS", "ruff": "NOT_RUN", "mypy": "NOT_RUN", "runtime": "NOT_RUN"},
}
(HERE / "first-draft-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: manifest[k] for k in ("status", "candidate", "sha256", "bytes")}, ensure_ascii=True))
