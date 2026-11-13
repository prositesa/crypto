"""R12 finite controls in the six existing leased unit-test files only."""

import ast
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).parent
changes = {}


def append(logical, additions, imports=()):
    original = (HERE / "original" / logical).read_text(encoding="utf-8")
    raw = original
    if imports:
        tree = ast.parse(raw)
        anchor = next(node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom)))
        rows = raw.splitlines(keepends=True)
        rows.insert(anchor.lineno - 1, "".join(f"{line}\n" for line in imports))
        raw = "".join(rows)
    if logical in {"tests/unit/domain/test_venues.py", "tests/unit/domain/test_usdm_funding_history.py", "tests/unit/service/test_binance_capabilities.py", "tests/unit/service/test_paper_profiles.py"}:
        raw += '\n\ndef _segment_code_donor(*_args: object, **_kwargs: object) -> object:\n    raise AssertionError("the segment code donor executed")\n'
    raw += additions
    ast.parse(raw)
    path = HERE / "candidate" / logical
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(raw, encoding="utf-8", newline="")
    changes[logical] = {"original_sha256": hashlib.sha256(original.encode("utf-8")).hexdigest(), "candidate_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "old_function_class_ast_exact": True, "runtime": "UNRUN", "new_scope": "Explicit DATA/hostile MODEL controls or original owned producer; no permission fabricated"}


append("tests/unit/domain/test_venues.py", '''


def test_original_segment_completion_retains_the_public_total_vocabulary() -> None:
    """Pure DATA: these original operations confer no native Source or admission."""
    guard, model = venues._native_segment_operations()
    assert guard is venues.require_binance_segment
    assert model is venues.margin_model_of
    assert {segment: model(segment) for segment in ContractVenue} == MODEL_OF
    for segment in BINANCE_SEGMENTS:
        assert guard(segment) is segment
    for segment in (BYBIT_LINEAR, OKX_SWAP, KRAKEN_PF):
        with pytest.raises(ValueError, match="not to Binance"):
            guard(segment)


@pytest.mark.parametrize("name", ["_segment", "venue_of", "require_binance_segment", "margin_model_of"])
@pytest.mark.parametrize("fault", ["alias", "code"])
def test_segment_completion_refuses_changed_originals_before_the_donor(
    monkeypatch: pytest.MonkeyPatch, name: str, fault: str
) -> None:
    """Pure defining-function custody; no Source registry is seeded or copied."""
    current = venues._native_segment_operations
    original = getattr(venues, name)
    assert isinstance(original, FunctionType)
    hits: list[bool] = []

    def donated(*_args: object, **_kwargs: object) -> object:
        hits.append(True)
        raise AssertionError("the segment supplier donor executed")

    with monkeypatch.context() as mutation:
        if fault == "alias":
            mutation.setattr(venues, name, donated)
        else:
            # Same function object; code identity must be authenticated, not names.
            mutation.setattr(original, "__code__", _segment_code_donor.__code__.replace(co_freevars=original.__code__.co_freevars))
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
        assert hits == []
    guard, model = current()
    assert guard(USD_M) is USD_M
    assert model(OKX_SWAP) is MarginModel.OKX_SWAP


@pytest.mark.parametrize("name", ["_VENUE_OF_SEGMENT", "_MARGIN_MODELS", "BINANCE_SEGMENTS"])
def test_segment_completion_refuses_equal_replacement_tables_and_restores(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    current = venues._native_segment_operations
    original = getattr(venues, name)
    replacement = (*original,) if name == "BINANCE_SEGMENTS" else MappingProxyType(dict(original))
    assert replacement == original
    assert replacement is not original
    with monkeypatch.context() as mutation:
        mutation.setattr(venues, name, replacement)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
    assert current()[1](COIN_M) is MarginModel.BINANCE_COINM


@pytest.mark.parametrize("name", ["isinstance", "TypeError", "ValueError"])
def test_segment_completion_refuses_consumed_namespace_alias_before_call(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    current = venues._native_segment_operations
    hits: list[bool] = []

    def donated(*_args: object, **_kwargs: object) -> object:
        hits.append(True)
        raise AssertionError("the consumed primitive donor executed")

    with monkeypatch.context() as mutation:
        mutation.setattr(venues, name, donated, raising=False)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
        assert hits == []
    assert current()[0](USD_M) is USD_M


@pytest.mark.parametrize("kind", [ContractVenue, VenueId, MarginModel])
def test_segment_completion_refuses_enum_hash_donor_before_table_lookup(
    monkeypatch: pytest.MonkeyPatch, kind: type[Enum]
) -> None:
    current = venues._native_segment_operations
    hits: list[bool] = []

    def donated(_value: object) -> int:
        hits.append(True)
        return 0

    with monkeypatch.context() as mutation:
        mutation.setattr(kind, "__hash__", donated)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
        assert hits == []
    assert current()[1](KRAKEN_PF) is MarginModel.KRAKEN_PF


def test_segment_completion_refuses_value_property_code_and_member_storage_donation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    current = venues._native_segment_operations
    descriptor = next(vars(base)["value"] for base in ContractVenue.__mro__ if "value" in vars(base))
    assert isinstance(descriptor, property)
    operation = descriptor.fget
    assert isinstance(operation, FunctionType)
    with monkeypatch.context() as mutation:
        mutation.setattr(operation, "__code__", _segment_code_donor.__code__.replace(co_freevars=operation.__code__.co_freevars))
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
    with monkeypatch.context() as mutation:
        mutation.setattr(USD_M, "_value_", "FOREIGN_MEMBER_DATA")
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
    assert current()[0](USD_M) is USD_M


def test_segment_completion_refuses_direct_enum_member_alias_donation() -> None:
    current = venues._native_segment_operations
    original = ContractVenue.USD_M
    try:
        type.__setattr__(ContractVenue, "USD_M", COIN_M)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
    finally:
        type.__setattr__(ContractVenue, "USD_M", original)
    assert current()[0](USD_M) is USD_M
''', ("from enum import Enum", "from types import FunctionType, MappingProxyType"))

append("tests/unit/domain/test_usdm_funding_history.py", '''


@pytest.mark.parametrize("segment", [ContractVenue.COIN_M, ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF])
def test_usdm_history_guard_refuses_every_other_segment_with_original_error(segment: ContractVenue) -> None:
    with pytest.raises(ValueError, match=r"^USD-M funding history requires its exact segment$"):
        UsdFundingHistoryRequest(venue=segment, symbol="BTCUSDT", limit=2)


@pytest.mark.parametrize("fault", ["getter_alias", "getter_code", "guard_alias", "guard_code"])
def test_usdm_history_authenticates_defining_supplier_before_getter_or_guard(
    monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    hits: list[bool] = []

    def donated(*_args: object, **_kwargs: object) -> object:
        hits.append(True)
        raise AssertionError("the USD-M history supplier donor executed")

    owner = history if fault.startswith("getter") else venues
    name = "_native_segment_operations" if fault.startswith("getter") else "require_binance_segment"
    original = getattr(owner, name)
    assert isinstance(original, FunctionType)
    with monkeypatch.context() as mutation:
        if fault.endswith("alias"):
            mutation.setattr(owner, name, donated)
        else:
            mutation.setattr(original, "__code__", _segment_code_donor.__code__.replace(co_freevars=original.__code__.co_freevars))
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            UsdFundingHistoryRequest(venue=ContractVenue.USD_M, symbol="BTCUSDT", limit=2)
        assert hits == []
    assert UsdFundingHistoryRequest(venue=ContractVenue.USD_M, symbol="BTCUSDT", limit=2).venue is ContractVenue.USD_M


def test_usdm_history_retains_original_type_error_before_symbol_interpretation() -> None:
    class ForeignSymbol:
        def __str__(self) -> str:
            raise AssertionError("foreign symbol conversion executed")

    invalid: dict[str, Any] = {"venue": "USD_M", "symbol": ForeignSymbol(), "limit": 2}
    with pytest.raises(ValueError, match=r"^USD-M funding history requires its exact segment$"):
        UsdFundingHistoryRequest(**invalid)
''', ("from types import FunctionType", "from trader_domain import usdm_funding_history as history, venues"))

append("tests/unit/paper/test_native_flat_pool.py", '''


@pytest.mark.parametrize("segment", [ContractVenue.COIN_M, ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF])
def test_native_flat_model_guard_does_not_adopt_a_foreign_profile_key(segment: ContractVenue) -> None:
    """Hostile MODEL only: unvalidated copies never confer native Source authority."""
    native = profile()
    hostile = native.model_copy(update={"key": InstrumentKey(segment, native.key.symbol)})
    shell = NativeFlatInstrumentGenesis.model_construct(
        kind="NATIVE_FLAT_POOL_V1", profile=hostile, initial_wallet=D(10000)
    )
    with pytest.raises(ValueError, match=r"^native flat initialization supports funded Binance USD-M/USDT only$"):
        shell.paper_only()
    healthy = NativeFlatInstrumentGenesis(
        kind="NATIVE_FLAT_POOL_V1", profile=native, initial_wallet=D(10000)
    )
    assert healthy.paper_only() is healthy
''', ("from trader_domain.contract_family import ContractVenue", "from trader_domain.venues import InstrumentKey"))

append("tests/unit/service/test_binance_capabilities.py", '''


@pytest.mark.parametrize("fault", ["getter_alias", "getter_code", "guard_alias", "guard_code"])
def test_native_capabilities_refuse_changed_supplier_without_registry_or_financial_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Original restored graph; donor controls never install a synthetic Source."""
    with handoff_rig(tmp_path) as current:
        async def scenario() -> None:
            _publish_data(monkeypatch)
            async with _native_parts(tmp_path, current) as (source, clock):
                before = source._bundle.repository.financial_snapshot()
                hits: list[bool] = []

                def donated(*_args: object, **_kwargs: object) -> object:
                    hits.append(True)
                    raise AssertionError("the native capability supplier donor executed")

                owner = capability_module if fault.startswith("getter") else venues
                name = "_native_segment_operations" if fault.startswith("getter") else "require_binance_segment"
                original = getattr(owner, name)
                assert isinstance(original, FunctionType)
                with monkeypatch.context() as mutation:
                    if fault.endswith("alias"):
                        mutation.setattr(owner, name, donated)
                    else:
                        mutation.setattr(original, "__code__", _segment_code_donor.__code__.replace(co_freevars=original.__code__.co_freevars))
                    with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
                        await source.snapshot(
                            InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
                            deadline_ns=clock.monotonic_ns() + 5_000_000_000,
                        )
                    assert hits == []
                    assert source._bundle.repository.financial_snapshot() == before
                healthy = await source.snapshot(
                    InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
                    deadline_ns=clock.monotonic_ns() + 5_000_000_000,
                )
                assert healthy is not None
                assert healthy.preplaced_stop == "UNPROVEN"
                assert healthy.close_position_stop is CapabilityStatus.UNVERIFIED
                assert source._bundle.repository.financial_snapshot() == before
        asyncio.run(scenario())
''', ("from types import FunctionType", "from trader.sys.service import binance_capabilities as capability_module", "from trader_domain import venues"))

append("tests/unit/service/test_paper_profiles.py", '''


@pytest.mark.parametrize("fault", ["getter_alias", "getter_code", "guard_alias", "guard_code", "helper_code", "helper_defaults"])
def test_owned_profile_loan_checks_new_supplier_before_any_donor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Actual original Core loan and public market; no donated Source or approval."""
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

        owner = venues
        name = "_native_segment_operations" if fault.startswith("getter") else "require_binance_segment"
        original = getattr(owner, name) if not fault.startswith("helper") else NativePaperProfileInputs.segment_operations
        assert isinstance(original, FunctionType)
        with monkeypatch.context() as mutation:
            if fault.endswith("alias"):
                mutation.setattr(owner, name, donated)
            elif fault == "helper_defaults":
                mutation.setattr(original, "__defaults__", (None,))
            else:
                mutation.setattr(original, "__code__", _segment_code_donor.__code__.replace(co_freevars=original.__code__.co_freevars))
            with pytest.raises(PaperConfigurationUnavailable, match=r"^(VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED|PAPER_PROFILE_ORIGINAL_SOURCE_REQUIRED)$"):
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


def test_original_financial_factory_fences_new_helper_before_argument_interpretation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Original factory custody negative only; invalid DATA never becomes a Source."""
    method = financial_module.NativePaperFinancialSource._segment_guard
    assert isinstance(method, FunctionType)
    original_code = method.__code__
    invalid: Any = None
    with monkeypatch.context() as mutation:
        mutation.setattr(method, "__code__", _segment_code_donor.__code__.replace(co_freevars=original_code.co_freevars))
        with pytest.raises(financial_module.NativePaperFinancialUnavailableError, match=r"^PAPER_FINANCIAL_CONSTRUCTOR_CHANGED$"):
            financial_module.load_native_flat_financial_source(invalid, invalid, invalid, (), deadline_ns=0)
    with pytest.raises(financial_module.NativePaperFinancialUnavailableError, match=r"^PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED$"):
        financial_module.load_native_flat_financial_source(invalid, invalid, invalid, (), deadline_ns=0)
    assert method.__code__ is original_code



def _segment_preimport_program() -> str:
    """Reuse the exact original isolated driver and its owned-loan/restoration oracles."""
    program = _PREIMPORT_ORIGINAL_CONTROL
    edits = (
        (
            'from trader_domain.venues import InstrumentKey',
            'from trader_domain import venues as venues_module\\n'
            'from trader_domain.venues import InstrumentKey',
        ),
        (
            'targets = {',
            'targets = {\\n    "segment_guard": (venues_module, '
            '"require_binance_segment", "_native_segment_operations"),',
        ),
        (
            'replacement in {"hub", "links", "risk_links", "instrument"}',
            'replacement in {"hub", "links", "risk_links", '
            '"instrument", "segment_guard"}',
        ),
        (
            '"PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED" if market_case',
            '"VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED" '
            'if replacement == "segment_guard" else '
            '"PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED" if market_case',
        ),
    )
    for original, changed in edits:
        assert program.count(original) == 1
        program = program.replace(original, changed, 1)
    alias_assertion = 'assert getattr(profiles, alias) is original'
    assert program.count(alias_assertion) == 2
    return program.replace(
        alias_assertion,
        'assert (profiles._NATIVE_SEGMENT_SUPPLIER[0] '
        'is venues_module._native_segment_operations if replacement == "segment_guard" '
        'else getattr(profiles, alias) is original)',
    )


def test_defining_segment_guard_donor_before_first_profile_import_never_runs(
    tmp_path: Path,
) -> None:
    """Real original Core/market driver; do not nominate a replacement as native authority."""
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [sys.executable, "-I", "-W", "error", "-c", _segment_preimport_program(), str(root), str(tmp_path / "child"), "segment_guard"],
        cwd=root, env=dict(os.environ), timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PROFILE_PREIMPORT_ORIGINAL_AND_HEALTHY_OK"]
''', ("from types import FunctionType", "from typing import Any", "from trader.sys.service import paper_financial_source as financial_module", "from trader_domain import venues"))

append("tests/unit/recon/test_account_reader.py", '''


@pytest.mark.parametrize("segment", [ContractVenue.COIN_M, ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP, ContractVenue.KRAKEN_PF])
def test_v3_usdm_config_qualification_refuses_other_typed_margin_models(segment: ContractVenue) -> None:
    """Hostile MODEL input: a copied row is DATA, not a FULL/native read receipt."""
    _, read, _ = _v3_projection_inputs()
    packet = read.segments[0]
    assert packet.positions is not None
    assert packet.positions.result.snapshot is not None
    original = packet.positions.result.snapshot[0]
    scope = VenueScope(book=original.scope.book, venue_id=venue_of(segment), segment=segment)
    changed = VenuePosition.model_validate(
        {**original.model_dump(mode="python"), "scope": scope, "key": InstrumentKey(segment, original.key.symbol)}, strict=True
    )
    with pytest.raises(ValueError, match=r"^RECON_POSITION_FACT_MISMATCH$"):
        model.same_read_position_config(read, changed)
    assert model.same_read_position_config(read, original) == (MarginType.ISOLATED, 2)


@pytest.mark.parametrize("segment", list(ContractVenue))
@pytest.mark.parametrize("unknown", [False, True])
def test_projection_margin_selection_keeps_known_models_and_does_not_default_unknown(
    segment: ContractVenue, unknown: bool
) -> None:
    """Private pure MODEL predicate only: no native provenance or read is created."""
    local, read, facts = _v3_projection_inputs()
    packet = read.segments[0]
    assert packet.positions is not None
    assert packet.positions.result.snapshot is not None
    original = packet.positions.result.snapshot[0]
    scope = VenueScope(book=original.scope.book, venue_id=venue_of(segment), segment=segment)
    key = InstrumentKey(segment, original.key.symbol)
    changed = VenuePosition.model_validate(
        {**original.model_dump(mode="python"), "scope": scope, "key": key, "margin_type": MarginType.UNKNOWN if unknown else MarginType.ISOLATED, "leverage": None if unknown else 2}, strict=True
    )
    fact = facts.positions[0]
    position = HeldPosition.model_validate(
        {**fact.position.model_dump(mode="python"), "venue": segment}, strict=True
    )
    changed_facts = replace(facts, positions=(replace(fact, scope=scope, position=position),))
    projection = model._Projection(local, read, changed_facts, model.compare(local, read))
    if unknown and segment is not ContractVenue.USD_M:
        with pytest.raises(ValueError, match=r"^RECON_POSITION_FACT_MISMATCH$"):
            model._project_position(projection, scope, changed)
        assert projection.positions == []
    else:
        model._project_position(projection, scope, changed)
        assert len(projection.positions) == 1
        assert projection.positions[0].venue is segment
        assert projection.positions[0].margin_type is MarginType.ISOLATED
        assert projection.positions[0].leverage == 2
''', ("from trader_domain.contract_family import ContractVenue", "from trader_domain.venue_models import VenueScope", "from trader_domain.venues import venue_of"))

(HERE / "UNIT_CONTROLS_WIP.json").write_text(json.dumps(changes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"existing_unit_files": len(changes), "old_definitions_held": True, "runtime": "UNRUN", "status": "WIP_STATIC_TYPE_AND_EXACT_API_QUALIFICATION_PENDING"}))
