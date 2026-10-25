from pathlib import Path
import ast, hashlib, json
BASE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate')
p='tests/unit/vault/test_file_vault_io.py'
s=(BASE/'preimages'/p).read_text(encoding='utf-8')
s=s.replace('from trader.admin.vault.vaultkey import VaultKey','from trader.admin.vault.vaultkey import IntakeProblem, VaultKey')
s+=r'''


def _reinitialize(world: World, keys: FileKeys | None = None) -> owner.FileVault:
    return owner.FileVault.reinitialize(
        str(world.directory), synthetic_keys(2) if keys is None else keys,
        expected_uid=os.getuid(), namespace=NAMESPACE, clock=world.clock,
    )


def _managed_ciphertexts(directory: Path) -> dict[str, bytes]:
    paths = [directory / "vault.tv1", directory / "vault.tv1.prev"]
    backup = directory / "backup"
    if backup.exists():
        paths.extend(backup.iterdir())
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in paths if path.exists() and path.is_file() and not path.is_symlink()
    }


def _retained_archives(directory: Path) -> list[Path]:
    lost = directory / "lost"
    return sorted(lost.iterdir()) if lost.exists() else []


def _assert_old_ciphertexts_retained(directory: Path, before: dict[str, bytes]) -> None:
    current = _managed_ciphertexts(directory)
    for relative, data in before.items():
        archived = [batch / relative for batch in _retained_archives(directory)]
        assert current.get(relative) == data or any(
            path.is_file() and path.read_bytes() == data for path in archived
        ), f"old ciphertext lost: {relative}"


def test_normal_create_still_refuses_existing_state_without_creating_lost(world: World) -> None:
    before = _managed_ciphertexts(world.directory)
    with pytest.raises(VaultExistsError):
        owner.FileVault.create(
            str(world.directory), synthetic_keys(2), expected_uid=os.getuid(),
            namespace=NAMESPACE, clock=world.clock,
        )
    assert _managed_ciphertexts(world.directory) == before
    assert not (world.directory / "lost").exists()


def test_reinitialize_archives_all_ten_generations_and_prev_without_old_key_reads(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(12):
        world.store("alpha", f"old-synthetic-{number}".encode())
    before = _managed_ciphertexts(world.directory)
    assert len(list((world.directory / "backup").iterdir())) == 10
    assert "vault.tv1.prev" in before
    original = owner.open_index_file
    observed = []

    def only_new(data: bytes, *args: Any, **kwargs: Any) -> Any:
        assert data not in before.values(), "reinitialize tried to authenticate lost-key data"
        observed.append(data)
        return original(data, *args, **kwargs)

    def no_plaintext(*_: object, **__: object) -> None:
        pytest.fail("reinitialize decrypted an old entry")

    monkeypatch.setattr(owner, "open_index_file", only_new)
    monkeypatch.setattr(owner, "open_entry_record", no_plaintext)
    vault = _reinitialize(world)
    assert observed
    assert vault.generation() == 1
    assert vault.names() == ()
    assert vault.check().entry_count == 0
    assert world.vault.status().state is owner.VaultState.KEY_WRONG
    batches = _retained_archives(world.directory)
    assert len(batches) == 1
    batch = batches[0]
    assert batch.name.startswith("reinit.")
    assert len(batch.name) == len("reinit.") + 16
    assert stat.S_IMODE(batch.stat().st_mode) == 0o700
    for relative, data in before.items():
        path = batch / relative
        assert path.read_bytes() == data
        assert path.stat().st_uid == os.getuid()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not (world.directory / "vault.tv1.prev").exists()
    assert [p.name for p in (world.directory / "backup").iterdir()] == ["vault.tv1.g000000000001"]
    # Restore native entry opening before exercising actual post-recovery CRUD.
    monkeypatch.undo()
    with Secret(b"new-synthetic-value") as value:
        vault.store("beta", value)
    assert vault.names() == ("beta",)
    assert vault.generation() == 2
    assert all((batch / name).read_bytes() == data for name, data in before.items())


def test_reinitialize_preserves_the_allowed_eleventh_interrupted_prune_member(world: World) -> None:
    before = (world.directory / "vault.tv1").read_bytes()
    backup = world.directory / "backup"
    for generation in range(2, 12):
        path = backup / f"vault.tv1.g{generation:012d}"
        path.write_bytes(before)
        path.chmod(0o600)
    members = _managed_ciphertexts(world.directory)
    assert len(list(backup.iterdir())) == 11
    assert _reinitialize(world).generation() == 1
    batch = _retained_archives(world.directory)[0]
    assert len(list((batch / "backup").iterdir())) == 11
    assert all((batch / name).read_bytes() == data for name, data in members.items())


@pytest.mark.parametrize("fault", ["empty", "corrupt", "unsupported"])
def test_reinitialize_preserves_safe_unopenable_ciphertext(world: World, fault: str) -> None:
    primary = world.directory / "vault.tv1"
    primary.unlink()
    primary.write_bytes({"empty": b"", "corrupt": b"synthetic-invalid-ciphertext", "unsupported": b"TV999"}[fault])
    primary.chmod(0o600)
    before = _managed_ciphertexts(world.directory)
    assert _reinitialize(world).names() == ()
    _assert_old_ciphertexts_retained(world.directory, before)


@pytest.mark.parametrize("kind", ["missing", "malformed", "next-only"])
def test_reinitialize_requires_a_delivered_current_key_before_mutation(
    world: World, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    keys = {
        "missing": FileKeys(None, None, (IntakeProblem.KEY_MISSING,)),
        "malformed": FileKeys(None, None, (IntakeProblem.KEY_MALFORMED,)),
        "next-only": FileKeys(None, synthetic_keys(2).current, ()),
    }[kind]
    before = _managed_ciphertexts(world.directory)

    def no_entropy(_: int) -> bytes:
        pytest.fail("missing current key consumed nonce entropy")

    monkeypatch.setattr(owner, "_owner_nonce", no_entropy)
    with pytest.raises(VaultUnavailableError) as caught:
        _reinitialize(world, keys)
    assert str(caught.value) == ("KEY_MALFORMED" if kind == "malformed" else "KEY_MISSING")
    _assert_closed_owner_frames(caught.value, "private-recovery-canary")
    assert _managed_ciphertexts(world.directory) == before
    assert not (world.directory / "lost").exists()


@pytest.mark.parametrize("relative", ["vault.tv1", "vault.tv1.prev", "backup/vault.tv1.g000000000001"])
@pytest.mark.parametrize("fault", ["symlink", "mode", "oversized", "fifo"])
def test_reinitialize_refuses_unsafe_ciphertext_without_replacing_primary(
    world: World, relative: str, fault: str
) -> None:
    world.store("alpha", b"old-synthetic")
    target = world.directory / relative
    original = (world.directory / "vault.tv1").read_bytes()
    if fault == "mode":
        target.chmod(0o644)
    else:
        target.unlink()
        if fault == "symlink":
            target.symlink_to(world.directory / "vault.lock")
        elif fault == "fifo":
            os.mkfifo(target, 0o600)
        else:
            target.write_bytes(b"x" * (owner.MAX_FILE_BYTES + 1))
            target.chmod(0o600)
    with pytest.raises(VaultPermissionError):
        _reinitialize(world)
    assert not (world.directory / "lost").exists()
    if relative != "vault.tv1":
        assert (world.directory / "vault.tv1").read_bytes() == original
    assert target.is_symlink() if fault == "symlink" else target.exists()


@pytest.mark.parametrize("fault", ["unknown-member", "twelfth", "lost-symlink", "lost-mode", "collision"])
def test_reinitialize_refuses_unknown_or_unsafe_archive_namespace(world: World, fault: str) -> None:
    backup = world.directory / "backup"
    primary = world.directory / "vault.tv1"
    before = primary.read_bytes()
    if fault == "unknown-member":
        bad = backup / "unowned"
        bad.write_bytes(b"synthetic")
        bad.chmod(0o600)
    elif fault == "twelfth":
        for generation in range(2, 13):
            path = backup / f"vault.tv1.g{generation:012d}"
            path.write_bytes(before)
            path.chmod(0o600)
    elif fault == "lost-symlink":
        (world.directory / "lost").symlink_to(backup, target_is_directory=True)
    else:
        lost = world.directory / "lost"
        lost.mkdir(mode=0o700)
        if fault == "lost-mode":
            lost.chmod(0o755)
        else:
            batch = lost / ("reinit." + "c" * 16)
            batch.mkdir(mode=0o700)
            sentinel = batch / "retained"
            sentinel.write_bytes(b"do-not-overwrite")
            sentinel.chmod(0o600)
    with pytest.MonkeyPatch.context() as patch:
        if fault == "collision":
            patch.setattr(owner, "_owner_token", lambda _: "c" * 16)
        with pytest.raises(VaultUnavailableError):
            _reinitialize(world)
    assert primary.read_bytes() == before
    if fault == "collision":
        assert sentinel.read_bytes() == b"do-not-overwrite"


@pytest.mark.parametrize("after", [False, True])
def test_archive_link_failure_cannot_reinitialize_or_delete_old_ciphertext(
    world: World, monkeypatch: pytest.MonkeyPatch, after: bool
) -> None:
    world.store("alpha", b"old-synthetic")
    before = _managed_ciphertexts(world.directory)
    link = owner._w_link

    def fail(source: str, target: str, **kwargs: Any) -> None:
        if after:
            link(source, target, **kwargs)
        raise OSError(errno.EIO, "private-archive-link-canary")

    monkeypatch.setattr(owner, "_w_link", fail)
    with pytest.raises(VaultStorageError) as caught:
        _reinitialize(world)
    _assert_closed_owner_frames(caught.value, "private-archive-link-canary")
    assert _managed_ciphertexts(world.directory) == before
    assert _retained_archives(world.directory)
    _assert_old_ciphertexts_retained(world.directory, before)


def test_archive_barrier_failure_refuses_before_primary_publication(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = _managed_ciphertexts(world.directory)
    sync = owner._w_fsync
    primary_attempts = []

    def fail_directory(fd: int) -> None:
        sync(fd)
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(errno.EIO, "private-archive-barrier-canary")

    def no_publish(*_: object, **__: object) -> None:
        primary_attempts.append(True)
        pytest.fail("primary publication happened before archive barriers returned")

    monkeypatch.setattr(owner, "_w_fsync", fail_directory)
    monkeypatch.setattr(owner, "_publish", no_publish)
    with pytest.raises(VaultStorageError):
        _reinitialize(world)
    assert primary_attempts == []
    assert _managed_ciphertexts(world.directory) == before
    _assert_old_ciphertexts_retained(world.directory, before)


@pytest.mark.parametrize("after", [False, True])
def test_reinitialize_preserves_uncertain_primary_publication_truth_and_durable_archive(
    world: World, monkeypatch: pytest.MonkeyPatch, after: bool
) -> None:
    world.store("alpha", b"old-synthetic")
    before = _managed_ciphertexts(world.directory)
    replace = owner._w_replace

    def fail(source: str, target: str, **kwargs: Any) -> None:
        if target == "vault.tv1":
            if after:
                replace(source, target, **kwargs)
            raise OSError(errno.EIO, "private-reinit-publication-canary")
        replace(source, target, **kwargs)

    monkeypatch.setattr(owner, "_w_replace", fail)
    with pytest.raises(VaultCommitUncertainError) as caught:
        _reinitialize(world)
    assert str(caught.value) == "COMMIT_UNCERTAIN"
    batch = _retained_archives(world.directory)[0]
    assert all((batch / name).read_bytes() == data for name, data in before.items())
    state = world.reopen(keys=synthetic_keys(2)).status().state
    assert state is (owner.VaultState.OPEN if after else owner.VaultState.KEY_WRONG)


def test_reinitialize_reports_committed_cleanup_failure_without_removing_the_archive(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store("alpha", b"old-synthetic")
    before = _managed_ciphertexts(world.directory)

    def fail(*_: object, **__: object) -> None:
        raise OSError(errno.EIO, "private-reinit-cleanup-canary")

    monkeypatch.setattr(owner, "_clear_reinitialized_history", fail)
    with pytest.raises(VaultCommittedCleanupError) as caught:
        _reinitialize(world)
    assert caught.value.committed is True
    _assert_closed_owner_frames(caught.value, "private-reinit-cleanup-canary")
    assert world.reopen(keys=synthetic_keys(2)).generation() == 1
    _assert_old_ciphertexts_retained(world.directory, before)


def test_reinitializing_again_never_prunes_or_modifies_an_earlier_archive(world: World) -> None:
    first = _managed_ciphertexts(world.directory)
    _reinitialize(world)
    first_batch = _retained_archives(world.directory)[0]
    second = _managed_ciphertexts(world.directory)
    assert _reinitialize(world, synthetic_keys(3)).names() == ()
    assert len(_retained_archives(world.directory)) == 2
    assert all((first_batch / name).read_bytes() == data for name, data in first.items())
    _assert_old_ciphertexts_retained(world.directory, second)


def _killed_reinitializer(directory: str, checkpoint: str, output: Any) -> None:
    link = owner._link_archive_member
    archive = owner._archive_reinitialization
    replace, sync = owner._w_replace, owner._w_fsync
    primary_replaced = False

    def stop() -> None:
        output.send("checkpoint")
        threading.Event().wait(30)
        raise AssertionError("parent did not kill checkpointed reinitializer")

    def linking(*args: Any, **kwargs: Any) -> None:
        if checkpoint == "before-archive-link":
            stop()
        link(*args, **kwargs)
        if checkpoint == "after-archive-link":
            stop()

    def archiving(*args: Any, **kwargs: Any) -> None:
        archive(*args, **kwargs)
        if checkpoint == "archive-durable":
            stop()

    def replacing(source: str, target: str, **kwargs: Any) -> None:
        nonlocal primary_replaced
        if target == "vault.tv1" and checkpoint == "before-primary":
            stop()
        replace(source, target, **kwargs)
        if target == "vault.tv1":
            primary_replaced = True
            if checkpoint == "after-primary":
                stop()

    def syncing(fd: int) -> None:
        sync(fd)
        if primary_replaced and checkpoint == "primary-durable":
            stop()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(owner, "_link_archive_member", linking)
        patch.setattr(owner, "_archive_reinitialization", archiving)
        patch.setattr(owner, "_w_replace", replacing)
        patch.setattr(owner, "_w_fsync", syncing)
        owner.FileVault.reinitialize(
            directory, synthetic_keys(2), expected_uid=os.getuid(),
            namespace=NAMESPACE, clock=SystemClock(),
        )


@pytest.mark.parametrize("checkpoint", [
    "before-archive-link", "after-archive-link", "archive-durable",
    "before-primary", "after-primary", "primary-durable",
])
def test_sigkill_reinitialization_never_loses_old_ciphertext(world: World, checkpoint: str) -> None:
    for number in range(11):
        world.store("alpha", f"old-synthetic-{number}".encode())
    before = _managed_ciphertexts(world.directory)
    context = multiprocessing.get_context("fork")
    receive, send = context.Pipe(duplex=False)
    process = context.Process(
        target=_killed_reinitializer, args=(str(world.directory), checkpoint, send)
    )
    process.start()
    send.close()
    try:
        assert receive.poll(10), "reinitializer did not reach the selected native stage"
        assert receive.recv() == "checkpoint"
        assert process.pid is not None
        os.kill(process.pid, signal.SIGKILL)
        process.join(10)
        assert process.exitcode == -signal.SIGKILL
    finally:
        if process.is_alive():
            process.kill()
            process.join(10)
        receive.close()
    _assert_old_ciphertexts_retained(world.directory, before)
    new = world.reopen(keys=synthetic_keys(2))
    old = world.reopen()
    assert old.status().allows_signing or new.status().allows_signing
    if new.status().allows_signing:
        assert new.names() == ()
        batch = _retained_archives(world.directory)[0]
        assert all((batch / name).read_bytes() == data for name, data in before.items())
'''
ast.parse(s)
(BASE/'source'/p).write_text(s,encoding='utf-8',newline='\n')
print(json.dumps({'path':p,'sha256':hashlib.sha256(s.encode()).hexdigest(),'new_function_count':len([n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef)])-len([n for n in ast.parse((BASE/'preimages'/p).read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef)]),'tests_executed':0}))
