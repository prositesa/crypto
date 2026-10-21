

def _original_configured_risk_read_body() -> FunctionType:
    """Observe the original public body, excluding its shared owner wrapper code."""
    held = PaperConfigurationOwner.risk_selection
    assert isinstance(held, FunctionType)
    closure = dict(zip(held.__code__.co_freevars, held.__closure__ or (), strict=True))
    original = closure["method"].cell_contents
    assert isinstance(original, FunctionType)
    assert original.__name__ == "risk_selection"
    return original


def _actual_configured_methods(world: _World) -> "tuple[PaperConfigurationOwner, RiskMethod, RiskMethod]":
    owner = world.runtime.configuration
    assert owner is not None
    binding = owner._binding
    assert binding is not None
    virtual = world.repository._capture_root().books[RiskBook.PAPER].virtual
    assert virtual is not None
    assert type(virtual.config) is custody._ConfigActive
    registered = binding.risk_selection.method
    active = virtual.config.activation.payload.risk_selection.method
    assert registered is not active
    return owner, registered, active


def test_native_stage_a_consumes_two_original_class_reads_without_another_method_factory() -> None:
    world = _world()
    owner, registered, _active = _actual_configured_methods(world)
    original = PaperConfigurationOwner.risk_selection(owner)
    assert original is not None
    root = world.repository._capture_root()
    requests = tuple(world.http.requests)
    observed: list[Any] = []

    def capture(frame: Any, result: Any) -> None:
        assert frame.f_locals["self"] is owner
        assert result is not None
        observed.append(result)

    with _on_return(_original_configured_risk_read_body(), capture):
        sample = world.source.collect_stage_a(world.intent())
    assert len(observed) == 2
    assert sample.method is observed[0].method
    assert sample.method is not registered
    assert sample.method == original.method
    assert sample.method.sigma_floor_crypto.as_tuple() == registered.sigma_floor_crypto.as_tuple()
    assert sample.method.ewma_lambda.hex() == registered.ewma_lambda.hex()
    assert observed[1].method == original.method
    assert tuple(world.http.requests) == requests
    assert world.repository._capture_root() is root
    assert world.streams.connect_attempts == 0


@pytest.mark.parametrize("attack", ["integer", "decimal-representation"])
def test_native_stage_a_cannot_accept_equally_changed_original_and_active_methods(attack: str) -> None:
    world = _world()
    owner, registered, active = _actual_configured_methods(world)
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    root = world.repository._capture_root()
    changed: list[tuple[dict[str, Any], str, Any]] = []
    try:
        for method in (registered, active):
            raw = vars(method)
            name = "kelly_recent_trades" if attack == "integer" else "sigma_floor_crypto"
            original = raw[name]
            changed.append((raw, name, original))
            raw[name] = (
                original + 1
                if attack == "integer"
                else prior._equal_decimal_with_extra_zero(original)
            )
        # The old consumer's ordinary equality still sees matching methods.
        assert registered == active
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert world.repository._capture_root() is root
    finally:
        for raw, name, original in reversed(changed):
            raw[name] = original
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    assert world.repository._capture_root() is root


@pytest.mark.parametrize("source", ["registered", "active"])
@pytest.mark.parametrize("timing", ["after-configuration", "after-derive"])
def test_native_stage_a_rechecks_private_configured_source_after_heavy_work(source: str, timing: str) -> None:
    world = _world()
    owner, registered, active = _actual_configured_methods(world)
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    method = registered if source == "registered" else active
    raw = vars(method)
    original = raw["kelly_recent_trades"]
    root = world.repository._capture_root()
    changed: list[bool] = []

    def mutate(_frame: Any, _result: Any) -> None:
        if changed:
            return
        raw["kelly_recent_trades"] = original + 1
        changed.append(True)

    observed = market_native._configuration if timing == "after-configuration" else derive_inputs
    try:
        with _on_return(observed, mutate), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert changed == [True]
        assert world.repository._capture_root() is root
    finally:
        raw["kelly_recent_trades"] = original
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    assert world.repository._capture_root() is root


def test_native_stage_a_final_method_comparison_keeps_decimal_representation() -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    baseline = PaperConfigurationOwner.risk_selection(owner)
    assert baseline is not None
    root = world.repository._capture_root()
    changed: list[tuple[dict[str, Any], Decimal]] = []

    def mutate(frame: Any, _result: Any) -> None:
        consumed = frame.f_locals["method"]
        original = consumed.sigma_floor_crypto
        assert changed == []
        changed.append((vars(consumed), original))
        consumed.__dict__["sigma_floor_crypto"] = prior._equal_decimal_with_extra_zero(original)
        assert consumed == baseline.method

    try:
        with _on_return(derive_inputs, mutate), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert len(changed) == 1
        assert world.repository._capture_root() is root
    finally:
        for raw, original in changed:
            raw["sigma_floor_crypto"] = original
    assert PaperConfigurationOwner.risk_selection(owner) == baseline


@pytest.mark.parametrize("name", ["risk_selection", "_read_risk_selection", "_fee_current"])
def test_native_stage_a_rejects_actual_owner_instance_shadow_without_donor_call(name: str) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    outward = PaperConfigurationOwner.risk_selection(owner)
    assert outward is not None
    assert name not in vars(owner)
    root = world.repository._capture_root()
    called: list[bool] = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append(True)
        return outward

    vars(owner)[name] = donor
    try:
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert called == []
        assert world.repository._capture_root() is root
    finally:
        del vars(owner)[name]
    assert PaperConfigurationOwner.risk_selection(owner) == outward


def test_native_stage_a_refuses_changed_class_getter_without_donor_call(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    outward = PaperConfigurationOwner.risk_selection(owner)
    assert outward is not None
    root = world.repository._capture_root()
    called: list[bool] = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append(True)
        return outward

    with monkeypatch.context() as mutation:
        mutation.setattr(PaperConfigurationOwner, "risk_selection", donor)
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
    assert called == []
    assert world.repository._capture_root() is root
    assert PaperConfigurationOwner.risk_selection(owner) == outward


@pytest.mark.parametrize("association", ["fixed-owner-index", "owner-repository"])
def test_native_stage_a_rejects_foreign_genuine_configuration_owner_before_read(association: str) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    args, _transport = prior._args()
    other = asyncio.run(native.build_virtual_account_runtime(**args))
    foreign = other.configuration
    assert foreign is not None
    assert PaperConfigurationOwner.risk_selection(foreign) is not None
    repository = world.repository
    root = repository._capture_root()
    original_index = repository._paper_configurations
    observed: list[bool] = []

    def capture(_frame: Any, _result: Any) -> None:
        observed.append(True)

    try:
        if association == "fixed-owner-index":
            repository._paper_configurations = other.clock_bundle.repository._paper_configurations
        else:
            owner._repository = other.clock_bundle.repository
        with _on_return(_original_configured_risk_read_body(), capture), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert observed == []
        assert repository._capture_root() is root
    finally:
        repository._paper_configurations = original_index
        owner._repository = repository
    assert PaperConfigurationOwner.risk_selection(owner) is not None


def test_native_stage_a_normalizes_existing_owner_storage_preflight_without_descriptor_call(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    root = world.repository._capture_root()
    called: list[bool] = []

    def donor(_owner: object) -> object:
        called.append(True)
        raise AssertionError("native preflight must reject before descriptor dispatch")

    with monkeypatch.context() as mutation:
        mutation.setattr(PaperConfigurationOwner, "_repository", property(donor), raising=False)
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
    assert called == []
    assert world.repository._capture_root() is root
    assert PaperConfigurationOwner.risk_selection(owner) is not None


def test_native_stage_a_keeps_original_final_reader_when_module_alias_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    world = _world()
    owner, registered, _active = _actual_configured_methods(world)
    outward = PaperConfigurationOwner.risk_selection(owner)
    assert outward is not None
    binding = owner._binding
    assert binding is not None
    settings = binding.loader_result
    raw, original = vars(registered), registered.kelly_recent_trades
    root = world.repository._capture_root()
    called: list[bool] = []
    changed: list[bool] = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append(True)
        return outward.method, settings

    def mutate(_frame: Any, _result: Any) -> None:
        assert changed == []
        raw["kelly_recent_trades"] = original + 1
        changed.append(True)
        monkeypatch.setattr(market_native, "_configuration", donor)

    try:
        with _on_return(derive_inputs, mutate), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert changed == [True]
        assert called == []
        assert world.repository._capture_root() is root
    finally:
        raw["kelly_recent_trades"] = original
    assert PaperConfigurationOwner.risk_selection(owner) == outward
