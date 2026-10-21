def _actual_producer_storage(
    owner: PaperConfigurationOwner,
) -> tuple[custody._NativeBinding, dict[str, object]]:
    """Read only THIS actual factory's original descriptor and private producer."""
    binding = owner._binding
    assert binding is not None
    storage: object = binding.dict_descriptor.__get__(binding.producer, binding.producer_type)
    assert type(storage) is dict
    assert storage is vars(binding.producer)
    assert type(binding.producer) is native._NativePaperConfiguration
    return binding, cast("dict[str, object]", storage)


def test_actual_finalized_builder_is_historical_active_model_not_initial_execution_receipt() -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    binding, storage = _actual_producer_storage(owner)
    assert storage["alive"] is False
    assert type(storage["stage"]) is str
    assert storage["stage"] == "ENDED"
    lifecycle = [
        (name, expected)
        for _row, link_storage, name, expected in binding.links
        if link_storage is storage and name in ("alive", "stage")
    ]
    assert len(lifecycle) == 2
    assert sum(name == "alive" and expected is True for name, expected in lifecycle) == 1
    assert sum(
        name == "stage" and type(expected) is str and expected == "COMPLETE"
        for name, expected in lifecycle
    ) == 1
    # Strict initial completion still rejects an ended builder. The retained
    # mode recognizes only its installed active model, not a finish-call receipt.
    assert not custody._binding_current(binding)
    assert custody._binding_current(binding, retained_model=True)
    activation = owner.capture().activation
    assert activation is not None
    root = runtime.clock_bundle.repository._capture_root()
    with prior._no_new_loader_or_clock_reads():
        selected = owner.fee_rates(BTC)
    assert selected is not None
    assert selected.maker_rate == activation.payload.selection.maker_rate
    assert selected.taker_rate == activation.payload.selection.taker_rate
    assert selected.as_of_utc_ns == activation.final_time.activation_utc_ns
    assert runtime.clock_bundle.repository._capture_root() is root


@pytest.mark.parametrize(
    ("alive", "stage"),
    [(True, "COMPLETE"), (False, "COMPLETE"), (True, "ENDED"), (False, "PROBING"), (0, "ENDED")],
    ids=("premature-complete", "mixed-incomplete", "mixed-live", "wrong-stage", "not-native-bool"),
)
def test_actual_retained_fee_model_refuses_premature_mixed_or_invalid_lifecycle(
    alive: object, stage: str,
) -> None:
    runtime = _runtime()
    owner = runtime.configuration
    assert owner is not None
    binding, storage = _actual_producer_storage(owner)
    baseline = owner.fee_rates(BTC)
    assert baseline is not None
    assert storage["alive"] is False
    assert storage["stage"] == "ENDED"
    original_alive, original_stage = storage["alive"], storage["stage"]
    root = runtime.clock_bundle.repository._capture_root()
    called: list[bool] = []

    def original_method_returned(_frame: FrameType, _result: Any) -> None:
        called.append(True)

    try:
        storage["alive"], storage["stage"] = alive, stage
        if alive is True and stage == "COMPLETE":
            # The original initialization checker stays strict and unchanged;
            # the retained fee source must not fall back to that live phase.
            assert custody._binding_current(binding)
        assert not custody._binding_current(binding, retained_model=True)
        with (
            _on_return(native._NativePaperConfiguration.validate, original_method_returned),
            prior._no_new_loader_or_clock_reads(),
        ):
            assert owner.fee_rates(BTC) is None
        assert called == []
        assert runtime.clock_bundle.repository._capture_root() is root
    finally:
        storage["alive"], storage["stage"] = original_alive, original_stage
    assert owner.fee_rates(BTC) == baseline
    assert runtime.clock_bundle.repository._capture_root() is root


@pytest.mark.parametrize("name", ["terminal", "settings"])
def test_retained_model_keeps_every_other_actual_native_link_strict(name: str) -> None:
    runtime, other_runtime = _runtime(), _runtime()
    owner, other_owner = runtime.configuration, other_runtime.configuration
    assert owner is not None
    assert other_owner is not None
    binding, storage = _actual_producer_storage(owner)
    _other_binding, other_storage = _actual_producer_storage(other_owner)
    baseline = owner.fee_rates(BTC)
    assert baseline is not None
    assert custody._binding_current(binding, retained_model=True)
    assert storage["alive"] is False and storage["stage"] == "ENDED"
    original, foreign_actual = storage[name], other_storage[name]
    assert foreign_actual is not original
    root = runtime.clock_bundle.repository._capture_root()
    called: list[bool] = []

    def original_method_returned(_frame: FrameType, _result: Any) -> None:
        called.append(True)

    try:
        # Another real invocation's value is still foreign: the two recognized
        # lifecycle leaves never loosen any other original source association.
        storage[name] = foreign_actual
        assert not custody._binding_current(binding, retained_model=True)
        with (
            _on_return(native._NativePaperConfiguration.validate, original_method_returned),
            prior._no_new_loader_or_clock_reads(),
        ):
            assert owner.fee_rates(BTC) is None
        assert called == []
        assert runtime.clock_bundle.repository._capture_root() is root
    finally:
        storage[name] = original
    assert owner.fee_rates(BTC) == baseline
    assert runtime.clock_bundle.repository._capture_root() is root
