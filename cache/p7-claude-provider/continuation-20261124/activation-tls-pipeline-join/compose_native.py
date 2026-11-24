"""CACHE-only finite operation framing and original bootstrap composition."""

from pathlib import Path

SOURCE = Path(__file__).parent / "source"

def edit(name, old, new, count=1):
    path = SOURCE / name
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == count, (name, old, text.count(old))
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

conn = "src/trader_safebox/gate/conn.py"
edit(conn, '_ROOT_DESCRIPTOR_VERBS: Final = frozenset({_ROOT_IMPORT_VERB, _ROOT_INIT_VERB, "release.export"})', '_ROOT_DESCRIPTOR_VERBS: Final = frozenset({_ROOT_IMPORT_VERB, _ROOT_INIT_VERB, "release.export"})\n_ROOT_DESCRIPTOR_OPERATIONS: Final = frozenset({("vault", "tls.initialize")})')
edit(conn, '        descriptor_verbs: frozenset[str] = frozenset({_ROOT_IMPORT_VERB}),\n    ) -> None:', '        descriptor_verbs: frozenset[str] = frozenset({_ROOT_IMPORT_VERB}),\n        *,\n        descriptor_operations: frozenset[tuple[str, str]] = frozenset(),\n    ) -> None:')
edit(conn, '            or not descriptor_verbs <= _ROOT_DESCRIPTOR_VERBS\n', '            or not descriptor_verbs <= _ROOT_DESCRIPTOR_VERBS\n            or type(descriptor_operations) is not frozenset\n            or not descriptor_operations <= _ROOT_DESCRIPTOR_OPERATIONS\n')
edit(conn, '        self.descriptor_verbs = descriptor_verbs\n', '        self.descriptor_verbs = descriptor_verbs\n        self.descriptor_operations = descriptor_operations\n')
edit(conn, '''        elif self.descriptors:
            raise FrameError("root import control verb refused")
        return request
''', '''        elif request.verb == "release.export" and request.verb in self.descriptor_verbs:
            if len(self.descriptors) != _ROOT_IMPORT_DESCRIPTORS:
                raise FrameError("root export needs three descriptors")
        elif (
            request.verb == "vault"
            and request.payload.get("operation") == "tls.initialize"
            and ("vault", "tls.initialize") in self.descriptor_operations
        ):
            if len(self.descriptors) != _ROOT_IMPORT_DESCRIPTORS:
                raise FrameError("root TLS needs three descriptors")
        elif self.descriptors:
            raise FrameError("root import control verb refused")
        return request
''')
edit(conn, '    descriptor_verbs: frozenset[str] = frozenset({_ROOT_IMPORT_VERB}),\n) -> tuple[Request, tuple[int, ...]]:', '    descriptor_verbs: frozenset[str] = frozenset({_ROOT_IMPORT_VERB}),\n    descriptor_operations: frozenset[tuple[str, str]] = frozenset(),\n) -> tuple[Request, tuple[int, ...]]:')
edit(conn, '    reader = _ImportFrameReader(connection, clock, descriptor_verbs)', '    reader = _ImportFrameReader(connection, clock, descriptor_verbs, descriptor_operations=descriptor_operations)')

rootsock = "src/trader_safebox/gate/rootsock.py"
edit(rootsock, '    if set(native) != {"release.health", "approval.initialize"} or set(owners) != {\n        "release.export"\n    }:', '    if set(native) != {"release.health", "approval.initialize"} or set(owners) not in (\n        {"release.export"}, {"release.export", "tls.initialize"}\n    ):')
edit(rootsock, 'not (set(native) | set(owners)) <= root_verbs()', 'not (set(native) | (set(owners) - {"tls.initialize"})) <= root_verbs()')
edit(rootsock, '                    lease, clock=clock, descriptor_verbs=frozenset(owners)\n', '                    lease, clock=clock, descriptor_verbs=frozenset(owners) - {"tls.initialize"},\n                    descriptor_operations=frozenset({("vault", "tls.initialize")}) if "tls.initialize" in owners else frozenset(),\n')
edit(rootsock, '                if request.verb in owners:\n                    answer = owners[request.verb](lease, request.payload, owned)', '                operation = "tls.initialize" if request.verb == "vault" and request.payload.get("operation") == "tls.initialize" else request.verb\n                if operation in owners:\n                    answer = owners[operation](lease, request.payload, owned)')
edit(rootsock, '                if request.verb in owners:\n                    return', '                if operation in owners:\n                    return')
edit(rootsock, '    importer: RootDescriptorOwner | None = None,\n) -> ConnectionHandler:', '    importer: RootDescriptorOwner | None = None,\n    tls_initializer: RootDescriptorOwner | None = None,\n) -> ConnectionHandler:')
edit(rootsock, '    descriptor_verbs = frozenset(table)\n', '    descriptor_verbs = frozenset(table)\n    operations = frozenset({("vault", "tls.initialize")}) if tls_initializer is not None else frozenset()\n')
edit(rootsock, '                lease, clock=clock, descriptor_verbs=descriptor_verbs\n', '                lease, clock=clock, descriptor_verbs=descriptor_verbs, descriptor_operations=operations\n')
edit(rootsock, '            owner = table.get(request.verb)\n', '            owner = tls_initializer if request.verb == "vault" and request.payload.get("operation") == "tls.initialize" else table.get(request.verb)\n')

server = "src/trader_safebox/gate/server.py"
edit(server, '        init_owner: InitOwner | None = None,\n    ) -> None:', '        init_owner: InitOwner | None = None,\n        tls_owner: TlsInitOwner | None = None,\n    ) -> None:')
edit(server, '                importer=None if import_owner is None else import_owner.handle,\n', '                importer=None if import_owner is None else import_owner.handle,\n                tls_initializer=None if tls_owner is None else tls_owner.handle,\n')
# TYPE_CHECKING keeps the existing server/rootsock composition cycle unchanged.
edit(server, 'from trader_safebox.vault.init_owner import InitOwner\n', 'from trader_safebox.vault.init_owner import InitOwner\nfrom trader_safebox.vault.tls_owner import TlsInitOwner\n')

sbx = "src/trader_safebox/sbx.py"
edit(sbx, 'from trader_safebox.vault.init_owner import BoundState, InitOwner\n', 'from trader_safebox.vault.init_owner import BoundState, InitOwner\nfrom trader_safebox.vault.tls_owner import TlsInitOwner\n')
edit(sbx, '    bound_state: BoundState | None = None\n', '    bound_state: BoundState | None = None\n    tls_owner: TlsInitOwner | None = None\n')
edit(sbx, '            descriptor_handlers={"release.export": export.handle},', '            descriptor_handlers={"release.export": export.handle, **({"tls.initialize": seams.tls_owner.handle} if seams.tls_owner is not None else {})},')
edit(sbx, '    init_owner: InitOwner | None = None,\n', '    init_owner: InitOwner | None = None,\n    tls_owner: TlsInitOwner | None = None,\n', count=2)
edit(sbx, '            listener.start_root_maintenance(clock, import_owner=import_owner, init_owner=init_owner)', '            listener.start_root_maintenance(clock, import_owner=import_owner, init_owner=init_owner, tls_owner=tls_owner)')
edit(sbx, '                layout, clock=clock, stop=stop, import_owner=import_owner, init_owner=init_owner\n', '                layout, clock=clock, stop=stop, import_owner=import_owner, init_owner=init_owner, tls_owner=tls_owner\n')
edit(sbx, '    *, import_owner: ImportOwner | None = None, init_owner: InitOwner | None = None\n', '    *, import_owner: ImportOwner | None = None, init_owner: InitOwner | None = None, tls_owner: TlsInitOwner | None = None\n')
edit(sbx, '            production_layout(), SystemClock(), import_owner=import_owner, init_owner=init_owner\n', '            production_layout(), SystemClock(), import_owner=import_owner, init_owner=init_owner, tls_owner=tls_owner\n')
edit(sbx, 'def bootstrap_bound(bound: BoundState) -> int:', 'def bootstrap_bound(bound: BoundState, *, tls_owner: TlsInitOwner | None = None) -> int:')
edit(sbx, '        bound_state=bound,\n', '        bound_state=bound,\n        tls_owner=tls_owner,\n')

bootstrap = "src/trader_safebox/bootstrap.py"
edit(bootstrap, 'from trader_safebox.vault.vaultkey import KeyIntake, read_key_intake\n', 'from trader_safebox.vault.vaultkey import KeyIntake, read_key_intake\nfrom trader_safebox.vault.tls_owner import TlsInitOwner\n')
edit(bootstrap, '    initializer: InitOwner,\n) -> int:', '    initializer: InitOwner,\n    tls_owner: TlsInitOwner | None = None,\n    *,\n    setup_only: bool = False,\n) -> int:')
edit(bootstrap, '    if metadata is not None:\n        bound = _bound(intake, metadata)', '    if setup_only:\n        for descriptor in metadata or ():\n            os.close(descriptor)\n        return sbx.bootstrap_maintenance(import_owner=owner, init_owner=initializer, tls_owner=tls_owner)\n    if metadata is not None:\n        bound = _bound(intake, metadata)')
edit(bootstrap, '            return sbx.bootstrap_bound(bound)', '            return sbx.bootstrap_bound(bound, tls_owner=tls_owner)')
edit(bootstrap, '    return sbx.bootstrap_maintenance(import_owner=owner, init_owner=initializer)', '    return sbx.bootstrap_maintenance(import_owner=owner, init_owner=initializer, tls_owner=tls_owner)')
edit(bootstrap, '    initializer = None\n', '    initializer = None\n    tls_owner = None\n')
edit(bootstrap, '        if len(sys.argv) != 1:\n', '        if tuple(sys.argv[1:]) not in {(), ("--tls-setup",)}:\n')
edit(bootstrap, '        initializer = InitOwner(intake, SystemClock())\n        return _start(intake, metadata, owner, initializer)', '        initializer = InitOwner(intake, SystemClock())\n        tls_owner = TlsInitOwner(intake, SystemClock())\n        return _start(intake, metadata, owner, initializer, tls_owner, setup_only=tuple(sys.argv[1:]) == ("--tls-setup",))')
edit(bootstrap, '                if initializer is not None:\n                    initializer.close()', '                try:\n                    if tls_owner is not None:\n                        tls_owner.close()\n                finally:\n                    if initializer is not None:\n                        initializer.close()')
