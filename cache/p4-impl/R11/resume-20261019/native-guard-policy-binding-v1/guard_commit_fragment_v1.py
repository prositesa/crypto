# Cache fragment to be inserted before class PaperGuardOwner in a copied module.
type _GuardCommitSlot = tuple[object, type[object], str, MemberDescriptorType, object]
type _GuardCommitSlots = tuple[_GuardCommitSlot, ...]
type _GuardCommitStorage = tuple[
    _NativeStorage, object, type[object], GetSetDescriptorType, dict[str, object]
]
type _GuardCommitLink = tuple[
    _NativeIdentityLink, dict[str, object] | MappingProxyType[str, object], str, object
]
type _GuardCommitModel = tuple[GuardOrigin, dict[str, object], tuple[object, ...], set[str]]
type _GuardCommitCutset = tuple[
    _GuardCommitSlots,
    tuple[_GuardCommitStorage, ...],
    tuple[_GuardCommitLink, ...],
    tuple[tuple[dict[str, object] | MappingProxyType[str, object], int], ...],
    tuple[_GuardCommitModel, ...],
    dict[str, object],
    tuple[object, ...],
    tuple[object, ...],
]


def _make_guard_commit_cutset(owner_kind: type[PaperGuardOwner]) -> tuple[
    Callable[[PaperGuardOwner, _Root, _Book, _NativeBinding, PaperGuardActivationPayload], _GuardCommitCutset],
    Callable[[_GuardCommitCutset], bool],
    Callable[[object, type[object], tuple[str, ...]], _GuardCommitSlots],
]:
    """Hold fixed native readers; private tuples originate in initial preparation."""
    model_dict = cast("GetSetDescriptorType", BaseModel.__dict__["__dict__"])
    model_fields_set = BaseModel.__dict__["__pydantic_fields_set__"]
    model_extra = BaseModel.__dict__["__pydantic_extra__"]
    model_private = BaseModel.__dict__["__pydantic_private__"]
    origin_kind, proxy = GuardOrigin, MappingProxyType
    origin_names = ("book", "source", "virtual_account_hash", "canary_source", "canary_other_venues")
    owner_names = tuple(name for name in _GUARD_OWNER_FIELDS if name != "_prepared")
    record_kinds = (
        PaperGuardActivationPayload, PaperGuardProfile, PaperGuardEvent,
        VirtualGenesisReceipt, _virtual_module.VirtualGenesis,
        PaperAccount, _ceilings_module.PaperVenueAccount, _ceilings_module.PaperPool,
        PaperSteps, *_RETAINED_WIRE_RECORDS,
    )
    native_kinds = (
        _NativeBinding, _NativePaperGuardLoad, _NativeGuardCompositionSeal,
        _NativeStorage, _NativeIdentityLink, _RiskSlotSnapshot,
    )
    schemas = tuple(
        (kind, tuple((field.name, vars(kind)[field.name]) for field in fields(kind)))
        for kind in (*record_kinds, *native_kinds)
    )

    def slots(value: object, kind: type[object], names: tuple[str, ...]) -> _GuardCommitSlots:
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

    def native_keys(storage: object, maximum: int) -> bool:
        return (
            type(storage) in (dict, proxy)
            and len(cast("Mapping[object, object]", storage)) <= maximum
            and all(type(name) is str for name in cast("Mapping[object, object]", storage))
        )

    def capture(
        owner: PaperGuardOwner,
        root: _Root,
        book: _Book,
        binding: _NativeBinding,
        payload: PaperGuardActivationPayload,
    ) -> _GuardCommitCutset:
        rows: list[_GuardCommitSlot] = []
        maps: list[tuple[dict[str, object] | MappingProxyType[str, object], int]] = []
        models: list[_GuardCommitModel] = []
        visited: set[int] = set()
        map_ids: set[int] = set()

        def remember_map(storage: dict[str, object] | MappingProxyType[str, object]) -> None:
            if id(storage) not in map_ids:
                maximum = len(storage)
                if not native_keys(storage, maximum):
                    raise TypeError("guard commit storage keys must be native text")
                map_ids.add(id(storage))
                maps.append((storage, maximum))

        def record(value: object, kind: type[object], *, deep: bool) -> None:
            selected = next((items for known, items in schemas if kind is known), None)
            if selected is None:
                raise TypeError("guard commit record has no finite original schema")
            added = slots(value, kind, tuple(name for name, _descriptor in selected))
            rows.extend(added)
            if deep:
                for _value, _kind, _name, _descriptor, item in added:
                    visit(item)

        def visit(value: object) -> None:
            if id(value) in visited:
                return
            visited.add(id(value))
            kind = type(value)
            if any(kind is known for known in record_kinds):
                record(value, kind, deep=True)
            elif kind is origin_kind:
                storage: object = model_dict.__get__(value, origin_kind)
                if type(storage) is not dict:
                    raise TypeError("guard origin requires original model storage")
                raw = cast("dict[str, object]", storage)
                if not native_keys(raw, len(origin_names)) or set(raw) != set(origin_names):
                    raise TypeError("guard origin requires complete exact native fields")
                field_set: object = model_fields_set.__get__(value, origin_kind)
                if (
                    type(field_set) is not set
                    or any(type(name) is not str for name in field_set)
                    or field_set != set(origin_names)
                    or model_extra.__get__(value, origin_kind) is not None
                    or model_private.__get__(value, origin_kind) is not None
                ):
                    raise TypeError("guard origin requires complete original model metadata")
                remember_map(raw)
                models.append((cast("GuardOrigin", value), raw, tuple(raw[name] for name in origin_names), cast("set[str]", field_set)))
            elif kind is tuple:
                for item in cast("tuple[object, ...]", value):
                    visit(item)
            elif kind is proxy:
                for key, item in cast("Mapping[object, object]", value).items():
                    if type(key) not in (str, CeilingKey, ContractFamily, VenueId):
                        raise TypeError("guard commit mapping key has no original native type")
                    visit(item)
            elif kind is dict:
                raise TypeError("guard commit evidence mappings must be privately frozen")
            elif kind is Decimal and not cast("Decimal", value).is_finite():
                raise TypeError("guard commit retains only original finite Decimal leaves")

        for value in (binding, binding.load, binding.composition):
            record(value, type(value), deep=False)
        for row, _owned, _kind, _descriptor, storage in binding.storages:
            record(row, _NativeStorage, deep=False)
            remember_map(storage)
        for row, storage, _name, _expected in binding.links:
            record(row, _NativeIdentityLink, deep=False)
            remember_map(storage)
        for row in binding.profile_slots:
            record(row, _RiskSlotSnapshot, deep=False)
        visit(binding.profile)
        visit(binding.load.genesis)
        visit(payload)
        producer_raw: object = binding.descriptor.__get__(binding.producer, binding.producer_type)
        if type(producer_raw) is not dict:
            raise TypeError("guard commit needs original source native storage")
        producer = cast("dict[str, object]", producer_raw)
        remember_map(producer)
        if producer.get("alive") is not True or producer.get("stage") != "COMPLETE":
            raise PaperGuardUnavailable("guard commit cutset must originate before finalization")
        owner_raw: object = vars(owner_kind)["__dict__"].__get__(owner, owner_kind)
        if type(owner_raw) is not dict:
            raise TypeError("guard commit needs original owner native storage")
        owner_storage = cast("dict[str, object]", owner_raw)
        remember_map(owner_storage)
        owner_values = tuple(owner_storage[name] for name in owner_names)
        financial = (root.head, book.revision, book.states, book.ledger, book.cash_holds)
        return (
            tuple(rows), tuple(binding.storages), tuple(binding.links), tuple(maps),
            tuple(models), producer, (owner_storage, *owner_values), financial,
        )

    def current(cutset: _GuardCommitCutset) -> bool:
        rows, storages, links, maps, models, producer, owner_values, _financial = cutset
        if not all(native_keys(storage, maximum) for storage, maximum in maps):
            return False
        for value, kind, name, descriptor, expected in rows:
            if (
                type(value) is not kind
                or vars(kind).get(name) is not descriptor
                or descriptor.__get__(value, kind) is not expected
            ):
                return False
        for row, owned, kind, descriptor, storage in storages:
            if (
                row.owner is not owned or row.kind is not kind
                or row.descriptor is not descriptor or row.storage is not storage
                or type(owned) is not kind or descriptor.__get__(owned, kind) is not storage
            ):
                return False
        alive_count, stage_count = 0, 0
        for row, storage, name, expected in links:
            if row.storage is not storage or row.name is not name or row.expected is not expected:
                return False
            actual = storage.get(name, _NATIVE_ABSENT)
            if storage is producer and name == "alive":
                if expected is not True or actual is not False:
                    return False
                alive_count += 1
            elif storage is producer and name == "stage":
                if type(expected) is not str or expected != "COMPLETE" or type(actual) is not str or actual != "ENDED":
                    return False
                stage_count += 1
            elif actual is not expected:
                return False
        if alive_count != 1 or stage_count != 1:
            return False
        for value, storage, values, field_set in models:
            if (
                type(value) is not origin_kind
                or model_dict.__get__(value, origin_kind) is not storage
                or len(storage) != len(origin_names)
                or any(storage.get(name, _NATIVE_ABSENT) is not expected for name, expected in zip(origin_names, values, strict=True))
                or model_fields_set.__get__(value, origin_kind) is not field_set
                or len(field_set) != len(origin_names)
                or any(type(name) is not str for name in field_set)
                or any(name not in field_set for name in origin_names)
                or model_extra.__get__(value, origin_kind) is not None
                or model_private.__get__(value, origin_kind) is not None
            ):
                return False
        owner_storage = cast("dict[str, object]", owner_values[0])
        return all(
            owner_storage.get(name, _NATIVE_ABSENT) is expected
            for name, expected in zip(owner_names, owner_values[1:], strict=True)
        )

    return capture, current, slots


_CAPTURE_GUARD_COMMIT, _GUARD_COMMIT_SOURCE_CURRENT, _GUARD_COMMIT_SLOTS = _make_guard_commit_cutset(PaperGuardOwner)
_GUARD_COMMIT_ENCODE = _wire_module.encode
