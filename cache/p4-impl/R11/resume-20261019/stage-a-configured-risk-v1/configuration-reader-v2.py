def _native_dict_descriptor(kind: type[object]) -> GetSetDescriptorType:
    descriptor = vars(kind)["__dict__"]
    if type(descriptor) is not GetSetDescriptorType:
        raise TypeError("native configured risk requires its original dictionary descriptor")
    return descriptor


def _native_member_descriptor(kind: type[object], name: str) -> MemberDescriptorType:
    descriptor = vars(kind)[name]
    if type(descriptor) is not MemberDescriptorType:
        raise TypeError("native configured risk requires its original association slots")
    return descriptor


def _make_configured_owner_reader() -> Callable[
    ["MemoryRiskRepository", "_Root", RiskBook, Mapping[RiskBook, PaperConfigurationOwner], object],
    PaperRiskSelection,
]:
    owner_kind, read_selection = PaperConfigurationOwner, PaperConfigurationOwner.risk_selection
    selection_kind = PaperRiskSelection
    owner_storage = _native_dict_descriptor(owner_kind)
    unavailable = PaperConfigurationUnavailable

    def read_owner(
        repository: "MemoryRiskRepository",
        root: "_Root",
        book: RiskBook,
        registry: Mapping[RiskBook, PaperConfigurationOwner],
        registration: object,
    ) -> PaperRiskSelection:
        owner = registry.get(book)
        if (
            type(owner) is not owner_kind
            or vars(owner_kind).get("risk_selection") is not read_selection
            or vars(owner_kind)["__dict__"] is not owner_storage
        ):
            raise NativeStageAUnavailable("Stage A original configured risk reader changed")
        raw: object = owner_storage.__get__(owner, owner_kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise NativeStageAUnavailable("Stage A configured owner keys changed")
        if (
            raw.get("_repository") is not repository
            or raw.get("_book") is not book
            or raw.get("_load") is not registration
        ):
            raise NativeStageAUnavailable("Stage A configuration belongs to another source")
        try:
            selected = read_selection(owner)
        except unavailable as exc:
            raise NativeStageAUnavailable("Stage A configured risk reader is unavailable") from exc
        if (
            repository._capture_root() is not root  # noqa: SLF001 - getter captures its own root
            or repository._paper_configurations is not registry  # noqa: SLF001 - retain actual index
        ):
            raise NativeStageAUnavailable("Stage A configuration changed during reading")
        if type(selected) is not selection_kind or selected.book is not book:
            raise NativeStageAUnavailable("native configured risk source is unavailable")
        return selected

    return read_owner


def _make_native_method_check() -> Callable[[object], None]:
    model_owner, method_kind = BaseModel, RiskMethod
    model_storage = _native_dict_descriptor(model_owner)

    def require_native_method(value: object) -> None:
        if type(value) is not method_kind or vars(model_owner)["__dict__"] is not model_storage:
            raise NativeStageAUnavailable("native configured method storage changed")
        raw: object = model_storage.__get__(value, method_kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise NativeStageAUnavailable("native configured method keys changed")

    return require_native_method


def _make_configuration_reader() -> Callable[
    ["MemoryRiskRepository", "_Root", RiskBook, RiskMethod | None], tuple[RiskMethod, Settings]
]:
    """Hold actual class operations/native storage; accept no donated read method."""
    virtual_kind, active_kind, settings_kind = _OwnedVirtual, _ConfigActive, Settings
    virtual_config = _native_member_descriptor(virtual_kind, "config")
    active_registration = _native_member_descriptor(active_kind, "registration")
    book_kind, registry_kind = RiskBook, MappingProxyType
    read_owner = _make_configured_owner_reader()
    require_native_method = _make_native_method_check()
    same_method = _same_risk_native

    def configuration(
        repository: "MemoryRiskRepository",
        root: "_Root",
        book: RiskBook,
        expected_method: RiskMethod | None,
    ) -> tuple[RiskMethod, Settings]:
        if repository._capture_root() is not root:  # noqa: SLF001 - same captured predecessor
            raise NativeStageAUnavailable("Stage A configuration predecessor changed")
        virtual = root.books[book].virtual
        if type(virtual) is not virtual_kind or vars(virtual_kind)["config"] is not virtual_config:
            raise NativeStageAUnavailable("Stage A requires the actual active book configuration")
        active: object = virtual_config.__get__(virtual, virtual_kind)
        if (
            type(active) is not active_kind
            or vars(active_kind)["registration"] is not active_registration
        ):
            raise NativeStageAUnavailable("Stage A active registration changed")
        registration: object = active_registration.__get__(active, active_kind)
        registry = repository._paper_configurations  # noqa: SLF001 - actual fixed native registry
        if type(registry) is not registry_kind or any(type(key) is not book_kind for key in registry):
            raise NativeStageAUnavailable("Stage A configured owner registry changed")
        selected = read_owner(repository, root, book, registry, registration)
        # A successful original owner read validated this exact registration.
        settings = cast("_NativePaperConfigLoad", registration).loader_result
        if type(settings) is not settings_kind:
            raise NativeStageAUnavailable("native configured values are absent")
        require_native_method(selected.method)
        if expected_method is not None:
            require_native_method(expected_method)
            if not same_method(selected.method, expected_method):
                raise NativeStageAUnavailable("native configured method changed during Stage A")
        # The owner already detached its exact validated originals. No ended
        # loader/validator or current RiskMethod factory is invoked here.
        return selected.method, settings

    return configuration


_configuration = _make_configuration_reader()


