def _guard_commit_slots(
    value: object, kind: type[object], names: tuple[str, ...]
) -> _GuardCommitSlots:
    if type(value) is not kind:
        raise TypeError("guard commit requires its original native record")
    result: list[_GuardCommitSlot] = []
    namespace = vars(kind)
    for name in names:
        descriptor = namespace.get(name)
        if (
            type(descriptor) is not MemberDescriptorType
            or descriptor.__objclass__ is not kind
            or descriptor.__name__ != name
        ):
            raise TypeError("guard commit requires original C slots")
        result.append((value, kind, name, descriptor, descriptor.__get__(value, kind)))
    return tuple(result)


def _guard_commit_native_keys(storage: object, maximum: int) -> bool:
    return (
        (type(storage) is dict or type(storage) is MappingProxyType)
        and len(cast("Mapping[object, object]", storage)) <= maximum
        and all(type(name) is str for name in cast("Mapping[object, object]", storage))
    )


def _make_guard_map_retainer(
    native_keys: Callable[[object, int], bool],
    maps: list[tuple[dict[str, object] | MappingProxyType[str, object], int]],
) -> Callable[[dict[str, object] | MappingProxyType[str, object]], None]:
    seen: set[int] = set()

    def remember(storage: dict[str, object] | MappingProxyType[str, object]) -> None:
        if id(storage) in seen:
            return
        maximum = len(storage)
        if not native_keys(storage, maximum):
            raise TypeError("guard commit storage keys must be native text")
        seen.add(id(storage))
        maps.append((storage, maximum))

    return remember


def _make_guard_origin_retention() -> tuple[
    Callable[[object, Callable[[dict[str, object] | MappingProxyType[str, object]], None]], _GuardCommitModel],
    Callable[[_GuardCommitModel], bool],
]:
    model_dict = cast("GetSetDescriptorType", BaseModel.__dict__["__dict__"])
    fields_set = BaseModel.__dict__["__pydantic_fields_set__"]
    extra = BaseModel.__dict__["__pydantic_extra__"]
    private = BaseModel.__dict__["__pydantic_private__"]
    kind = GuardOrigin
    names = ("book", "source", "virtual_account_hash", "canary_source", "canary_other_venues")
    native_keys = _guard_commit_native_keys

    def capture(
        value: object,
        remember: Callable[[dict[str, object] | MappingProxyType[str, object]], None],
    ) -> _GuardCommitModel:
        storage: object = model_dict.__get__(value, kind)
        field_set: object = fields_set.__get__(value, kind)
        if (
            type(storage) is not dict
            or not native_keys(storage, len(names))
            or set(cast("dict[str, object]", storage)) != set(names)
        ):
            raise TypeError("guard origin requires complete original native fields")
        raw = cast("dict[str, object]", storage)
        if not metadata(value, field_set):
            raise TypeError("guard origin requires complete original model metadata")
        remember(raw)
        return cast("GuardOrigin", value), raw, tuple(raw[name] for name in names), cast("set[str]", field_set)

    def metadata(value: object, field_set: object) -> bool:
        return (
            type(field_set) is set
            and len(cast("set[object]", field_set)) == len(names)
            and all(type(name) is str for name in cast("set[object]", field_set))
            and all(name in cast("set[str]", field_set) for name in names)
            and extra.__get__(value, kind) is None
            and private.__get__(value, kind) is None
        )

    def current(row: _GuardCommitModel) -> bool:
        value, storage, values, original_fields = row
        return (
            type(value) is kind
            and model_dict.__get__(value, kind) is storage
            and native_keys(storage, len(names))
            and len(storage) == len(names)
            and all(storage.get(name, _NATIVE_ABSENT) is expected for name, expected in zip(names, values, strict=True))
            and fields_set.__get__(value, kind) is original_fields
            and metadata(value, original_fields)
        )

    return capture, current


def _guard_commit_record_slots(
    value: object,
    schemas: tuple[tuple[type[object], tuple[str, ...]], ...],
    slots: Callable[[object, type[object], tuple[str, ...]], _GuardCommitSlots],
) -> _GuardCommitSlots:
    kind = type(value)
    selected = next((names for known, names in schemas if kind is known), None)
    if selected is None:
        raise TypeError("guard commit record has no finite original schema")
    return slots(value, kind, selected)


def _guard_commit_evidence_keys(keys: tuple[object, ...]) -> bool:
    kinds = str, CeilingKey, ContractFamily, VenueId
    return all(any(type(key) is kind for kind in kinds) for key in keys)


def _make_guard_evidence_visitor(
    record_kinds: tuple[type[object], ...],
    record: Callable[[object], _GuardCommitSlots],
    capture_origin: Callable[[object, Callable[[dict[str, object] | MappingProxyType[str, object]], None]], _GuardCommitModel],
    remember: Callable[[dict[str, object] | MappingProxyType[str, object]], None],
    rows: list[_GuardCommitSlot],
    models: list[_GuardCommitModel],
    evidence_maps: list[_GuardCommitEvidenceMap],
) -> Callable[[object], None]:
    seen: set[int] = set()
    valid_keys = _guard_commit_evidence_keys
    origin_kind, proxy = GuardOrigin, MappingProxyType

    def visit(value: object) -> None:
        if id(value) in seen:
            return
        seen.add(id(value))
        kind = type(value)
        if any(kind is known for known in record_kinds):
            added = record(value)
            rows.extend(added)
            for _value, _kind, _name, _descriptor, item in added:
                visit(item)
        elif kind is origin_kind:
            models.append(capture_origin(value, remember))
        elif kind is tuple:
            for item in cast("tuple[object, ...]", value):
                visit(item)
        elif kind is proxy:
            evidence = cast("MappingProxyType[object, object]", value)
            keys = tuple(evidence)
            if not valid_keys(keys):
                raise TypeError("guard commit mapping key has no original native type")
            values = tuple(evidence[key] for key in keys)
            evidence_maps.append((evidence, keys, values))
            for item in values:
                visit(item)
        elif kind is dict:
            raise TypeError("guard commit evidence mappings must be privately frozen")
        elif kind is Decimal and not cast("Decimal", value).is_finite():
            raise TypeError("guard commit retains only original finite Decimal leaves")

    return visit


def _guard_commit_capture_native(
    binding: _NativeBinding,
    record: Callable[[object], _GuardCommitSlots],
    remember: Callable[[dict[str, object] | MappingProxyType[str, object]], None],
) -> _GuardCommitSlots:
    rows: list[_GuardCommitSlot] = []
    for value in (binding, binding.load, binding.composition):
        rows.extend(record(value))
    for row, _owned, _kind, _descriptor, storage in binding.storages:
        rows.extend(record(row))
        remember(storage)
    for row, storage, _name, _expected in binding.links:
        rows.extend(record(row))
        remember(storage)
    for row in binding.profile_slots:
        rows.extend(record(row))
    return tuple(rows)


def _guard_commit_slots_current(rows: _GuardCommitSlots) -> bool:
    return all(
        type(value) is kind
        and vars(kind).get(name) is descriptor
        and descriptor.__get__(value, kind) is expected
        for value, kind, name, descriptor, expected in rows
    )


def _guard_commit_storages_current(storages: tuple[_GuardCommitStorage, ...]) -> bool:
    return all(
        row.owner is owned
        and row.kind is kind
        and row.descriptor is descriptor
        and row.storage is storage
        and type(owned) is kind
        and descriptor.__get__(owned, kind) is storage
        for row, owned, kind, descriptor, storage in storages
    )


def _guard_commit_completion(name: str, expected: object, actual: object) -> bool:
    if name == "alive":
        return expected is True and actual is False
    return (
        type(expected) is str
        and expected == "COMPLETE"
        and type(actual) is str
        and actual == "ENDED"
    )


def _make_guard_link_current() -> Callable[[tuple[_GuardCommitLink, ...], dict[str, object]], bool]:
    completion = _guard_commit_completion
    absent = _NATIVE_ABSENT

    def current(links: tuple[_GuardCommitLink, ...], producer: dict[str, object]) -> bool:
        count = 0
        seen: set[str] = set()
        for row, storage, name, expected in links:
            if row.storage is not storage or row.name is not name or row.expected is not expected:
                return False
            actual = storage.get(name, absent)
            if storage is producer and name in ("alive", "stage"):
                if not completion(name, expected, actual):
                    return False
                count += 1
                seen.add(name)
            elif actual is not expected:
                return False
        return count == _GUARD_COMMIT_CELL_PARTS and seen == {"alive", "stage"}

    return current


def _make_guard_evidence_current() -> Callable[[_GuardCommitEvidenceMap], bool]:
    proxy = MappingProxyType
    valid_keys = _guard_commit_evidence_keys

    def current(row: _GuardCommitEvidenceMap) -> bool:
        evidence, keys, values = row
        if type(evidence) is not proxy or len(evidence) != len(keys):
            return False
        actual_keys = tuple(evidence)
        return (
            valid_keys(actual_keys)
            and all(actual is expected for actual, expected in zip(actual_keys, keys, strict=True))
            and all(evidence[key] is expected for key, expected in zip(keys, values, strict=True))
        )

    return current


def _make_guard_owner_current(
    names: tuple[str, ...],
) -> Callable[[tuple[object, ...]], bool]:
    native_keys, absent = _guard_commit_native_keys, _NATIVE_ABSENT

    def current(values: tuple[object, ...]) -> bool:
        storage = cast("dict[str, object]", values[0])
        return native_keys(storage, len(_GUARD_OWNER_FIELDS)) and all(
            storage.get(name, absent) is expected
            for name, expected in zip(names, values[1:], strict=True)
        )

    return current


def _make_guard_commit_cutset(
    owner_kind: type[PaperGuardOwner],
) -> tuple[
    Callable[[PaperGuardOwner, _Root, _Book, _NativeBinding, PaperGuardActivationPayload], _GuardCommitCutset],
    Callable[[_GuardCommitCutset], bool],
    Callable[[object, type[object], tuple[str, ...]], _GuardCommitSlots],
]:
    """Hold finite native readers before any source callback; no live lookup at CAS."""
    record_kinds = (
        PaperGuardActivationPayload, PaperGuardProfile, PaperGuardEvent,
        VirtualGenesisReceipt, _virtual_module.VirtualGenesis, PaperAccount,
        _ceilings_module.PaperVenueAccount, _ceilings_module.PaperPool,
        PaperSteps, *_RETAINED_WIRE_RECORDS,
    )
    native_kinds = (_NativeBinding, _NativePaperGuardLoad, _NativeGuardCompositionSeal, _NativeStorage, _NativeIdentityLink, _RiskSlotSnapshot)
    schemas = tuple((kind, tuple(field.name for field in fields(kind))) for kind in (*record_kinds, *native_kinds))
    slots, record_slots = _guard_commit_slots, _guard_commit_record_slots
    native_keys, capture_native = _guard_commit_native_keys, _guard_commit_capture_native
    map_retainer, make_visitor = _make_guard_map_retainer, _make_guard_evidence_visitor
    capture_origin, origin_current = _make_guard_origin_retention()
    slot_current, storage_current = _guard_commit_slots_current, _guard_commit_storages_current
    link_current, evidence_current = _make_guard_link_current(), _make_guard_evidence_current()
    owner_names = tuple(name for name in _GUARD_OWNER_FIELDS if name != "_prepared")
    owner_current = _make_guard_owner_current(owner_names)
    owner_descriptor = vars(owner_kind)["__dict__"]

    def record(value: object) -> _GuardCommitSlots:
        return record_slots(value, schemas, slots)

    def capture(
        owner: PaperGuardOwner, root: _Root, book: _Book,
        binding: _NativeBinding, payload: PaperGuardActivationPayload,
    ) -> _GuardCommitCutset:
        maps: list[tuple[dict[str, object] | MappingProxyType[str, object], int]] = []
        models: list[_GuardCommitModel] = []
        evidence_maps: list[_GuardCommitEvidenceMap] = []
        remember = map_retainer(native_keys, maps)
        rows = list(capture_native(binding, record, remember))
        visit = make_visitor(record_kinds, record, capture_origin, remember, rows, models, evidence_maps)
        visit(binding.profile)
        visit(binding.load.genesis)
        visit(payload)
        producer_raw: object = binding.descriptor.__get__(binding.producer, binding.producer_type)
        owner_raw: object = owner_descriptor.__get__(owner, owner_kind)
        if type(producer_raw) is not dict or type(owner_raw) is not dict:
            raise TypeError("guard commit needs original source and owner native storage")
        producer = cast("dict[str, object]", producer_raw)
        owner_storage = cast("dict[str, object]", owner_raw)
        remember(producer)
        remember(owner_storage)
        if producer.get("alive") is not True or producer.get("stage") != "COMPLETE":
            raise PaperGuardUnavailable("guard commit cutset must originate before finalization")
        owner_values = tuple(owner_storage[name] for name in owner_names)
        financial = (root.head, book.revision, book.states, book.ledger, book.cash_holds)
        return (tuple(rows), tuple(binding.storages), tuple(binding.links), tuple(maps), tuple(models), producer, (owner_storage, *owner_values), financial, tuple(evidence_maps))

    def current(cutset: _GuardCommitCutset) -> bool:
        rows, storages, links, maps, models, producer, owner_values, _financial, evidence_maps = cutset
        return (
            owner_current(owner_values)
            and all(native_keys(storage, maximum) for storage, maximum in maps)
            and slot_current(rows)
            and storage_current(storages)
            and link_current(links, producer)
            and all(evidence_current(row) for row in evidence_maps)
            and all(origin_current(row) for row in models)
        )

    return capture, current, slots
