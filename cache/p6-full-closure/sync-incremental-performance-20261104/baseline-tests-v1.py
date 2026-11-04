


def test_sync_parses_the_recoverable_base_once_per_round(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    laptop = world.clone("laptop")
    laptop.write(".cache/retained.txt", "first evidence\n")
    laptop.sync()
    previous = laptop.git("rev-parse", "origin/sync-state")
    original = sync.load_base
    reads: list[Path] = []

    def load(ctx: Context) -> sync.Base:
        reads.append(ctx.state_dir)
        return original(ctx)

    monkeypatch.setattr(sync, "load_base", load)
    laptop.write(".cache/next.txt", "second evidence\n")
    laptop.sync()
    assert reads == [laptop.state_dir]
    assert world.state_files()["cache/retained.txt"] == b"first evidence\n"
    assert world.state_files()["cache/next.txt"] == b"second evidence\n"
    assert _origin_has(world, previous, "sync-state")
    stored = json.loads((laptop.state_dir / "base.json").read_text(encoding="utf-8"))
    assert stored["commit"] == laptop.git("rev-parse", "origin/sync-state")


@pytest.mark.parametrize("new_body", [False, True])
def test_uncached_frozen_copies_scan_every_body_but_import_only_new_unique_bytes(
    world: World, monkeypatch: pytest.MonkeyPatch, new_body: bool
) -> None:
    laptop = world.clone("laptop")
    old = "already stored evidence\n" * 128
    fresh = b"new independent evidence\n" * 128
    laptop.commit("tracked.txt", old, "already held object")
    for index in range(4):
        laptop.write(f".cache/copy-{index}/source.txt", old)
    if new_body:
        for index in range(2):
            laptop.write(f".cache/new-{index}/source.txt", fresh)
    original_scan = sync.content_reason
    scanned: list[bytes] = []
    imported: list[bytes] = []

    def scan(data: bytes, *, assignments: bool = False) -> str | None:
        scanned.append(data)
        return original_scan(data, assignments=assignments)

    def observe(
        argv: Sequence[str], *, cwd: Path | None = None, env: Mapping[str, str] | None = None,
        stdin: bytes | None = None, timeout: float = sync.QUICK_TIMEOUT_S,
    ) -> Done:
        if sync.git_subcommand(argv) == "fast-import":
            assert stdin is not None
            imported.append(stdin)
        return laptop.runner(argv, cwd=cwd, env=env, stdin=stdin, timeout=timeout)

    ctx = sync.make_context(
        laptop.path, runner=observe, environ=laptop.env, home=laptop.home, system="Linux"
    )
    monkeypatch.setattr(sync, "content_reason", scan)
    walk = sync.Walk()
    sync.walk_folder(sync.Folder("cache", laptop.cache(""), is_cache=True), walk, windows=False)
    local = sync.select_local(ctx, walk, sync.Base(), {}, store=True)
    assert len(scanned) == len(local.versions) == (6 if new_body else 4)
    assert not local.cached
    assert local.skipped == []
    assert len(imported) == int(new_body)
    if new_body:
        assert imported[0].count(b"blob\n") == 1
        assert old.encode() not in imported[0]
        assert fresh in imported[0]
    for index in range(4):
        version = local.versions[f"cache/copy-{index}/source.txt"]
        assert sync.read_blobs(ctx.git, [version.sha])[version.sha] == old.encode()
    if new_body:
        for index in range(2):
            version = local.versions[f"cache/new-{index}/source.txt"]
            assert sync.read_blobs(ctx.git, [version.sha])[version.sha] == fresh


def test_selected_blob_lookup_failure_stops_before_any_import_or_base_change(world: World) -> None:
    laptop = world.clone("laptop")
    laptop.write(".cache/evidence.txt", "must remain recoverable\n")
    ctx = sync.make_context(
        laptop.path, runner=laptop.runner, environ=laptop.env, home=laptop.home, system="Linux"
    )
    walk = sync.Walk()
    sync.walk_folder(sync.Folder("cache", laptop.cache(""), is_cache=True), walk, windows=False)
    base = sync.Base()
    def refuse(argv: Sequence[str]) -> Done | None:
        if sync.git_subcommand(argv) == "cat-file" and "--batch" in argv:
            return Done(1, b"", b"injected lookup failure")
        return None
    laptop.runner.instead = refuse
    with pytest.raises(sync.SyncError, match="injected lookup failure"):
        sync.select_local(ctx, walk, base, {}, store=True)
    assert base == sync.Base()
    assert not (laptop.state_dir / "base.json").exists()
    assert laptop.cache("evidence.txt").read_bytes() == b"must remain recoverable\n"
    assert not [call for call in laptop.runner.calls if sync.git_subcommand(call) == "fast-import"]
