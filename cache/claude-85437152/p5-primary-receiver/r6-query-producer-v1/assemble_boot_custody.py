"""Text-only addition to existing original runtime metadata completion."""

prepared_name = "src/trader/risk/paper_prepared.py"
prepared = load(prepared_name)
prepared = once(prepared,
    "    system_worker: tuple[_Surface, ...] | None = None\n",
    "    system_worker: tuple[_Surface, ...] | None = None\n"
    "    query_boot: tuple[FunctionType, FunctionType, FunctionType] | None = None\n")
prepared = once(prepared,
    '        else None,\n    )\n\n\ndef _runtime_storage(',
    '        else None,\n'
    '        cast("tuple[FunctionType, FunctionType, FunctionType]", namespace.get("_NATIVE_QUERY_BOOT_ROLES")),\n'
    '    )\n\n\ndef _runtime_storage(')
prepared = once(prepared,
    '    metadata_kind = _RuntimeMetadata\n',
    '    queries: weakref.WeakKeyDictionary[_RuntimeMetadata, tuple[object, tuple[tuple[object, ...], ...]]] = weakref.WeakKeyDictionary()\n'
    '    metadata_kind = _RuntimeMetadata\n'
    '    query_slot = cast("MemberDescriptorType", vars(metadata_kind)["query_boot"])\n')
query_helpers = '''    def query_snapshot(value: object) -> tuple[object, tuple[tuple[object, ...], ...]]:
        if type(value) is not tuple or len(value) != len(("issuer", "getter", "original")) or any(type(fn) is not FunctionType for fn in value):
            raise InvalidCommit("PAPER_PRIMARY_QUERY_ORIGINAL_BOOT_ROLES_REQUIRED")
        return value, tuple(
            (fn, fn.__code__, fn.__globals__, fn.__defaults__, fn.__kwdefaults__, fn.__closure__,
             tuple(cell.cell_contents for cell in (fn.__closure__ or ())))
            for fn in value
        )

    def query_current(metadata: _RuntimeMetadata) -> bool:
        expected = queries.get(metadata)
        if expected is None or vars(metadata_kind).get("query_boot") is not query_slot:
            return False
        value = cast("tuple[FunctionType, FunctionType, FunctionType]", query_slot.__get__(metadata, metadata_kind))
        module = sys.modules.get("trader.sys.service.paper_runtime")
        if type(module) is not ModuleType or value is not expected[0]:
            return False
        namespace = vars(module)
        if (
            namespace.get("_NATIVE_QUERY_BOOT_ROLES") is not value
            or any(namespace.get(name) is not fn for name, fn in zip(
                ("_ISSUE_NATIVE_QUERY_BOOT", "_REQUIRE_NATIVE_QUERY_BOOT", "_CHECK_NATIVE_QUERY_BOOT"), value, strict=True
            ))
        ):
            return False
        actual = query_snapshot(value)
        return all(
            all(left is right for left, right in zip(current[:-1], baseline[:-1], strict=True))
            and all(left is right for left, right in zip(
                cast("tuple[object, ...]", current[-1]), cast("tuple[object, ...]", baseline[-1]), strict=True
            ))
            for current, baseline in zip(actual[1], expected[1], strict=True)
        )

'''
prepared = once(prepared, '    def declare() -> _RuntimeMetadata:\n', query_helpers + '    def declare() -> _RuntimeMetadata:\n')
prepared = once(prepared,
    '        systems[result] = system_snapshot(system_slot.__get__(result, metadata_kind))\n',
    '        systems[result] = system_snapshot(system_slot.__get__(result, metadata_kind))\n'
    '        queries[result] = query_snapshot(query_slot.__get__(result, metadata_kind))\n')
prepared = once(prepared,
    '        expected = systems.get(metadata)\n',
    '        if not query_current(metadata):\n            return False\n'
    '        expected = systems.get(metadata)\n')
outputs[prepared_name] = prepared
native = once(native, '        "system_worker",\n', '        "system_worker",\n        "query_boot",\n')
native = once(native,
    '    surfaces = (values[0], values[1], *(values[-1] or ()))\n',
    '''    workers = tuple(slot.__get__(metadata, row[4]) for slot in row[5] if slot.__name__ == "system_worker")
    if len(workers) != 1:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_STORAGE_REQUIRED")
    surfaces = (values[0], values[1], *(workers[0] or ()))
''')
native = once(native,
    '    functions = tuple(\n        (\n            name,\n            fn,\n            fn.__code__,\n            fn.__globals__,\n            fn.__closure__,\n            tuple(cell.cell_contents for cell in fn.__closure__ or ()),\n            fn.__defaults__,\n            fn.__kwdefaults__,\n        )\n        for name, fn in (\n            *((name, namespace[name]) for name in names),\n            (None, nested),\n',
    '''    query_current = dict(zip(contained.__code__.co_freevars, (cell.cell_contents for cell in contained.__closure__ or ()), strict=True)).get("query_current")
    if type(query_current) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    query_snapshot = dict(zip(query_current.__code__.co_freevars, (cell.cell_contents for cell in query_current.__closure__ or ()), strict=True)).get("query_snapshot")
    if type(query_snapshot) is not FunctionType:
        raise InvalidCommit("PAPER_OPERATING_ORIGINAL_RUNTIME_HELPERS_REQUIRED")
    functions = tuple(
        (
            name,
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
            fn.__defaults__,
            fn.__kwdefaults__,
        )
        for name, fn in (
            *((name, namespace[name]) for name in names),
            (None, nested),
            (None, query_current),
            (None, query_snapshot),
''')
outputs[np_name] = native
