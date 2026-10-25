from pathlib import Path
import ast
B=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate')
p=B/'source/tests/unit/vault/test_file_vault_io.py'
s=p.read_text(encoding='utf-8')
s=s.replace('''    def linking(*args: Any, **kwargs: Any) -> None:
        if checkpoint == "before-archive-link":
            stop()
        link(*args, **kwargs)
        if checkpoint == "after-archive-link":
            stop()
''','''    def at(stage: str) -> None:
        if checkpoint == stage:
            stop()

    def linking(*args: Any, **kwargs: Any) -> None:
        at("before-archive-link")
        link(*args, **kwargs)
        at("after-archive-link")
''')
s=s.replace('''        if checkpoint == "archive-durable":
            stop()
''','''        at("archive-durable")
''')
s=s.replace('''        if target == "vault.tv1" and checkpoint == "before-primary":
            stop()
''','''        if target == "vault.tv1":
            at("before-primary")
''')
s=s.replace('''            if checkpoint == "after-primary":
                stop()
''','''            at("after-primary")
''')
s=s.replace('''        if primary_replaced and checkpoint == "primary-durable":
            stop()
''','''        if primary_replaced:
            at("primary-durable")
''')
s+=r'''


@pytest.mark.parametrize("fault", ["corrupt", "wrong-key"])
def test_reinitialize_authenticates_new_candidate_before_archiving_or_publication(
    world: World, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    before = _managed_ciphertexts(world.directory)
    sealer = owner.seal_index_file
    foreign = synthetic_keys(3).current
    assert foreign is not None

    def substitute(
        subkeys: Subkeys,
        index: VaultIndex,
        generation: int,
        written_utc_ns: int,
        nonce_source: Callable[[int], bytes],
        *,
        expected_namespace: str,
    ) -> bytes:
        data = sealer(
            foreign if fault == "wrong-key" else subkeys, index, generation,
            written_utc_ns, nonce_source, expected_namespace=expected_namespace,
        )
        return data if fault == "wrong-key" else data[:-1] + bytes([data[-1] ^ 1])

    def forbidden(*_: object, **__: object) -> None:
        pytest.fail("unauthenticated new recovery candidate mutated filesystem")

    monkeypatch.setattr(owner, "seal_index_file", substitute)
    monkeypatch.setattr(owner, "_archive_reinitialization", forbidden)
    monkeypatch.setattr(owner, "_publish", forbidden)
    with pytest.raises(VaultUnavailableError):
        _reinitialize(world)
    assert _managed_ciphertexts(world.directory) == before
    assert not (world.directory / "lost").exists()
'''
ast.parse(s)
p.write_text(s,encoding='utf-8',newline='\n')
