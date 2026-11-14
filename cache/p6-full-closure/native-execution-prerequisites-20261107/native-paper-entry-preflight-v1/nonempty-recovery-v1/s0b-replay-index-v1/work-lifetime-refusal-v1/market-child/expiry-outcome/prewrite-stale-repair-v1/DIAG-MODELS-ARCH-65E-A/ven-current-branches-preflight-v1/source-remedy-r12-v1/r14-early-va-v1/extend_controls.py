"""R14 controls reuse real original Core/loan and original full constructor fixtures."""

import ast
from pathlib import Path


HERE = Path(__file__).parent
path = HERE / "candidate/tests/unit/service/test_paper_profiles.py"
text = path.read_text(encoding="utf-8")


def replace_function(raw, name, value):
    node = next(n for n in ast.parse(raw).body if isinstance(n, ast.FunctionDef) and n.name == name)
    start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    lines = raw.splitlines(keepends=True)
    return "".join(lines[:start - 1]) + value + "".join(lines[node.end_lineno:])


new = r'''@pytest.mark.parametrize(
    "fault",
    [
        "getter_alias", "getter_code", "guard_alias", "guard_code",
        "helper_code", "helper_defaults", "checker_alias", "checker_code",
        "primitive_alias", "root_record_alias",
    ],
)
def test_owned_profile_loan_checks_new_supplier_before_any_donor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Actual owned Core loan; no Source, Writer or permission is donated."""
    world = native_world()
    _serve(world)
    _read(world)
    run_async(world.bundle.metered_rest.fetch_server_time())
    with _core(tmp_path / "core", world.clock) as (settings, store):
        loan = load_native_paper_profile_inputs(settings, store, deadline_ns=_deadline(world.clock))
        before = store.startup_call(lambda _owner, writer: store.configuration_generation(writer))
        hits: list[bool] = []

        def donated(*_args: object, **_kwargs: object) -> object:
            hits.append(True)
            raise AssertionError("the original profile supplier donor executed")

        owner = virtual_module if fault.startswith("checker") else venues
        name = "_original_native_functions" if fault.startswith("checker") else "_native_segment_operations" if fault.startswith("getter") else "require_binance_segment"
        original = getattr(owner, name) if not fault.startswith("helper") else NativePaperProfileInputs.segment_operations
        assert isinstance(original, FunctionType)
        with monkeypatch.context() as mutation:
            if fault == "primitive_alias":
                mutation.setattr(virtual_module, "any", donated, raising=False)
            elif fault == "root_record_alias":
                root = virtual_module._PAPER_SEGMENT_ROOT
                clone = (*root,)
                assert clone == root
                assert clone is not root
                mutation.setattr(virtual_module, "_PAPER_SEGMENT_ROOT", clone)
            elif fault.endswith("alias"):
                mutation.setattr(owner, name, donated)
            elif fault == "helper_defaults":
                mutation.setattr(original, "__defaults__", (None,))
            else:
                mutation.setattr(original, "__code__", _segment_code_donor.__code__.replace(co_freevars=original.__code__.co_freevars))
            with pytest.raises(
                PaperConfigurationUnavailable,
                match=r"^(VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED|PAPER_PROFILE_ORIGINAL_SOURCE_REQUIRED)$",
            ):
                native_usdm_paper_profile(
                    loan, world.source, _KEY,
                    rtt_max_age_ns=NS_PER_S, deadline_ns=_deadline(world.clock),
                )
            assert hits == []
            assert store.startup_call(lambda _owner, writer: store.configuration_generation(writer)) == before
        selected = native_usdm_paper_profile(
            loan, world.source, _KEY,
            rtt_max_age_ns=NS_PER_S, deadline_ns=_deadline(world.clock),
        )
        assert selected.maximum_quantity == 1000
        assert selected.market_maximum_quantity == 120
        assert store.startup_call(lambda _owner, writer: store.configuration_generation(writer)) == before
        assert not Path(settings.bootstrap.paths.data_dir, "paper.db").exists()
'''
text = replace_function(text, "test_owned_profile_loan_checks_new_supplier_before_any_donor", new)

new = r'''def _segment_preimport_program() -> str:
    """Same real original isolated driver; new hostile pair is never nominated."""
    program = _PREIMPORT_ORIGINAL_CONTROL
    edits = (
        (
            "from trader_domain.venues import InstrumentKey",
            "from trader_domain import venues as venues_module\nfrom trader_domain.venues import InstrumentKey",
        ),
        (
            "targets = {",
            'targets = {\n    "segment_guard": (venues_module, "require_binance_segment", "_native_segment_operations"),\n    "segment_pair": (venues_module, "_native_segment_operations", "_native_segment_operations"),',
        ),
        (
            "calls = []",
            "calls = []\noriginal_segment_declaration = venues_module._NATIVE_SEGMENT_SUPPLIER\nearlier_segment_origin = virtual_module._PAPER_SEGMENT_EARLY\nassert earlier_segment_origin[0][0][0] is earlier_segment_origin[5][2]",
        ),
        (
            'replacement in {"hub", "links", "risk_links", "instrument"}',
            'replacement in {"hub", "links", "risk_links", "instrument", "segment_guard", "segment_pair"}',
        ),
        (
            '"PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED" if market_case',
            '"native configuration invocation changed" if replacement == "segment_pair" else "VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED" if replacement == "segment_guard" else "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED" if market_case',
        ),
    )
    for original, changed in edits:
        assert program.count(original) == 1
        program = program.replace(original, changed, 1)
    arm = "setattr(owner, name, donated)"
    assert program.count(arm) == 2
    armed = (
        "setattr(owner, name, donated)\n"
        "                if replacement == 'segment_pair':\n"
        "                    venues_module._NATIVE_SEGMENT_SUPPLIER = (donated, donated.__code__, donated.__globals__, donated.__closure__, tuple(cell.cell_contents for cell in donated.__closure__ or ()), donated.__defaults__, donated.__kwdefaults__)"
    )
    # The original accessor branch uses 16 spaces, the ordinary branch 8.
    program = program.replace(arm, armed, 1)
    program = program.replace("        " + arm + "\n        try:", "        " + armed.replace("                if", "        if").replace("                    venues", "            venues") + "\n        try:", 1)
    restore = "setattr(owner, name, original)"
    lines = program.splitlines(keepends=True)
    restored = []
    for line in lines:
        restored.append(line)
        if line.strip() == restore:
            prefix = line[: len(line) - len(line.lstrip())]
            restored.extend((prefix + "if replacement == 'segment_pair':\n", prefix + "    venues_module._NATIVE_SEGMENT_SUPPLIER = original_segment_declaration\n"))
    program = "".join(restored)
    alias_assertion = "assert getattr(profiles, alias) is original"
    assert program.count(alias_assertion) == 2
    return program.replace(
        alias_assertion,
        "assert (profiles.NativePaperProfileInputs.__dict__['_segment_configuration'][0][0] is earlier_segment_origin if replacement.startswith('segment') else getattr(profiles, alias) is original)",
    )
'''
text = replace_function(text, "_segment_preimport_program", new)

# Keep the original one-mode public control selector and add the exact hostile
# matching getter+metadata case to that already-new control only.
node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == "test_defining_segment_guard_donor_before_first_profile_import_never_runs")
rows = text.splitlines(keepends=True)
source = "".join(rows[node.lineno - 1:node.end_lineno])
source = source.replace("    tmp_path: Path,\n", "    tmp_path: Path, replacement: str,\n")
source = source.replace('"segment_guard",', 'replacement,')
source = '@pytest.mark.parametrize("replacement", ["segment_guard", "segment_pair"])\n' + source
text = replace_function(text, node.name, source)

addition = r'''


@contextmanager
def _actual_constructor_enum_truth_observer() -> Iterator[list[int]]:
    """Arm only after original guard returns; no Clock/Source/Writer is replaced."""
    constructor = financial_module.NativePaperFinancialSource.__init__
    guard = financial_module.NativePaperFinancialSource._segment_guard
    assert isinstance(constructor, FunctionType)
    assert isinstance(guard, FunctionType)
    tool = next(value for value in range(6) if sys.monitoring.get_tool(value) is None)
    sys.monitoring.use_tool_id(tool, "native-constructor-enum-truth")
    absent = object()
    original = vars(ContractVenue).get("__bool__", absent)
    counts = [0, 0, 0]

    def donated(_segment: object) -> bool:
        counts[0] += 1
        return True

    def restore() -> None:
        if original is absent:
            if "__bool__" in vars(ContractVenue):
                type.__delattr__(ContractVenue, "__bool__")
        else:
            type.__setattr__(ContractVenue, "__bool__", original)

    def returned(code: CodeType, _offset: int, value: object) -> None:
        if code is guard.__code__ and value is ContractVenue.USD_M:
            counts[1] += 1
            type.__setattr__(ContractVenue, "__bool__", donated)
        elif code is constructor.__code__:
            counts[2] += 1
            restore()

    sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
    sys.monitoring.set_local_events(tool, guard.__code__, sys.monitoring.events.PY_RETURN)
    sys.monitoring.set_local_events(tool, constructor.__code__, sys.monitoring.events.PY_RETURN)
    try:
        yield counts
    finally:
        restore()
        sys.monitoring.set_local_events(tool, guard.__code__, 0)
        sys.monitoring.set_local_events(tool, constructor.__code__, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)


def test_actual_original_financial_constructor_never_truth_tests_guard_enum(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Original complete producer graph; observer grants no native permission."""
    async def scenario() -> None:
        with _actual_constructor_enum_truth_observer() as counts:
            async with actual_initial_case(initial_inputs, monkeypatch) as case:
                assert type(case.financial) is financial_module.NativePaperFinancialSource
                assert counts[1] > 0
                assert counts[2] == 1
                assert counts[0] == 0
                assert case.financial.policy is not None
        assert counts[0] == 0
    asyncio.run(scenario())
'''
text += addition
imports = '''from tests.unit.service.test_native_paper_initial_state import InitialInputs, actual_initial_case, initial_inputs
from trader.admin.ctl import virtual_account as virtual_module
'''
first = next(n for n in ast.parse(text).body if isinstance(n, (ast.Import, ast.ImportFrom)))
rows = text.splitlines(keepends=True)
text = "".join(rows[:first.lineno - 1]) + imports + "".join(rows[first.lineno - 1:])
assert not any(isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets) for n in ast.parse(text).body)
text += '\n\n__all__ = ["initial_inputs"]\n'
ast.parse(text)
path.write_text(text, encoding="utf-8", newline="")
print("R14 actual-owned/new-import-pair/constructor controls authored; no execution")
