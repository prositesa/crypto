

def _callback_key(text: str, called: list[str]) -> str:
    class ForeignKey(str):
        __slots__ = ()

        def __hash__(self) -> int:
            called.append("hash")
            return str.__hash__(self)

        def __eq__(self, other: object) -> bool:
            called.append("equality")
            return str.__eq__(self, other) is True

    return ForeignKey(text)


def test_native_stage_a_refuses_consumed_method_key_before_hash_or_equality_callbacks() -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    baseline = PaperConfigurationOwner.risk_selection(owner)
    assert baseline is not None
    root = world.repository._capture_root()
    changed: list[tuple[Any, dict[str, Any]]] = []
    called: list[str] = []

    def mutate(frame: Any, _result: Any) -> None:
        consumed = frame.f_locals["method"]
        original = vars(consumed)
        altered = dict(original)
        value = altered.pop("sigma_floor_crypto")
        altered[_callback_key("sigma_floor_crypto", called)] = value
        changed.append((consumed, original))
        object.__setattr__(consumed, "__dict__", altered)
        called.clear()  # Key insertion belongs to setup, before the guarded comparison.

    try:
        with _on_return(derive_inputs, mutate), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert len(changed) == 1
        assert called == []
        assert world.repository._capture_root() is root
    finally:
        for consumed, original in changed:
            object.__setattr__(consumed, "__dict__", original)
    assert PaperConfigurationOwner.risk_selection(owner) == baseline


def test_native_stage_a_refuses_owner_storage_key_before_hash_or_equality_callbacks() -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    baseline = PaperConfigurationOwner.risk_selection(owner)
    assert baseline is not None
    root = world.repository._capture_root()
    original = vars(owner)
    changed = dict(original)
    called: list[str] = []
    value = changed.pop("_repository")
    changed[_callback_key("_repository", called)] = value
    object.__setattr__(owner, "__dict__", changed)
    called.clear()
    try:
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert called == []
        assert world.repository._capture_root() is root
    finally:
        object.__setattr__(owner, "__dict__", original)
    assert PaperConfigurationOwner.risk_selection(owner) == baseline


def test_native_stage_a_refuses_native_proxy_registry_key_before_hash_or_equality_callbacks() -> None:
    """Actual dict-backed native proxy boundary, not arbitrary foreign mapping internals."""
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    baseline = PaperConfigurationOwner.risk_selection(owner)
    assert baseline is not None
    repository = world.repository
    root = repository._capture_root()
    original = repository._paper_configurations
    changed: dict[Any, Any] = dict(original)
    called: list[str] = []
    value = changed.pop(RiskBook.PAPER)
    changed[_callback_key(RiskBook.PAPER.value, called)] = value
    repository._paper_configurations = MappingProxyType(changed)
    called.clear()
    try:
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert called == []
        assert repository._capture_root() is root
    finally:
        repository._paper_configurations = original
    assert PaperConfigurationOwner.risk_selection(owner) == baseline


@pytest.mark.parametrize("slot", ["virtual-config", "active-registration"])
def test_native_stage_a_refuses_changed_association_slot_without_descriptor_dispatch(slot: str, monkeypatch: pytest.MonkeyPatch) -> None:
    world = _world()
    owner, _registered, _active = _actual_configured_methods(world)
    assert PaperConfigurationOwner.risk_selection(owner) is not None
    root = world.repository._capture_root()
    virtual = root.books[RiskBook.PAPER].virtual
    assert virtual is not None
    kind, name = (type(virtual), "config") if slot == "virtual-config" else (type(virtual.config), "registration")
    called: list[bool] = []

    def donor(_original: object) -> object:
        called.append(True)
        raise AssertionError("actual C-slot identity must be checked before descriptor dispatch")

    with monkeypatch.context() as mutation:
        mutation.setattr(kind, name, property(donor))
        with pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
    assert called == []
    assert world.repository._capture_root() is root
    assert PaperConfigurationOwner.risk_selection(owner) is not None
