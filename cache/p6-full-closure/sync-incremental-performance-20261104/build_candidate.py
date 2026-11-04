from pathlib import Path
import ast
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/sync-incremental-performance-20261104'
names = ['scripts/sync_state.py', 'tests/unit/scaffold/test_sync_state.py']
for name in names:
    original = out / 'original' / name
    original.parent.mkdir(parents=True, exist_ok=True)
    assert not original.exists()
    original.write_bytes((root / name).read_bytes())
source = (root / names[0]).read_text(encoding='utf-8')
anchor = '\n\ndef read_blobs(git: Git, shas: Sequence[str]) -> dict[str, bytes]:\n'
helper = '''

def write_selected_blobs(git: Git, blobs: Sequence[tuple[str, bytes]]) -> None:
    """Import only selected bytes not already held exactly by Git; preserve every variant."""
    present: dict[str, bytes] = {}
    for batch in read_blobs_batched(git, {sha: len(data) for sha, data in blobs}):
        present.update(batch)
    needed = dict.fromkeys(data for sha, data in blobs if present.get(sha) != data)
    write_blobs(git, list(needed))
'''
assert source.count(anchor) == 1
source = source.replace(anchor, helper + anchor)
old = '    pending: list[bytes] = []\n'
assert source.count(old) == 1
source = source.replace(old, '    pending: list[tuple[str, bytes]] = []\n')
source = source.replace('                pending.append(data)\n', '                pending.append((sha, data))\n')
assert source.count('write_blobs(ctx.git, pending)') == 2
source = source.replace('write_blobs(ctx.git, pending)', 'write_selected_blobs(ctx.git, pending)')
old = '''def sync_state(ctx: Context, report: Report) -> None:
    """The state folders' two-way merge, up to PUSH_ROUNDS rounds when pushes race."""
    base = load_base(ctx)
'''
new = '''def sync_state(ctx: Context, report: Report, *, base: Base | None = None) -> None:
    """The state folders' two-way merge, up to PUSH_ROUNDS rounds when pushes race."""
    base = load_base(ctx) if base is None else base
'''
assert source.count(old) == 1
source = source.replace(old, new)
old = '    ensure_manifest(ctx, remote, load_base(ctx))\n'
assert source.count(old) == 1
source = source.replace(old, '    base = load_base(ctx)\n    ensure_manifest(ctx, remote, base)\n')
old = '    _step(report, "state", lambda: sync_state(ctx, report))\n'
assert source.count(old) == 1
source = source.replace(old, '    _step(report, "state", lambda: sync_state(ctx, report, base=base))\n')
test = (root / names[1]).read_text(encoding='utf-8')
addition = '''


def test_sync_parses_the_recoverable_base_once_per_round(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    laptop = world.clone("laptop")
    laptop.write(".cache/retained.txt", "first evidence\\n")
    laptop.sync()
    previous = laptop.git("rev-parse", "origin/sync-state")
    original = sync.load_base
    reads: list[Path] = []

    def load(ctx: Context) -> sync.Base:
        reads.append(ctx.state_dir)
        return original(ctx)

    monkeypatch.setattr(sync, "load_base", load)
    laptop.write(".cache/next.txt", "second evidence\\n")
    laptop.sync()
    assert reads == [laptop.state_dir]
    assert world.state_files()["cache/retained.txt"] == b"first evidence\\n"
    assert world.state_files()["cache/next.txt"] == b"second evidence\\n"
    assert _origin_has(world, previous, "sync-state")
    stored = json.loads((laptop.state_dir / "base.json").read_text(encoding="utf-8"))
    assert stored["commit"] == laptop.git("rev-parse", "origin/sync-state")


@pytest.mark.parametrize("new_body", [False, True])
def test_uncached_frozen_copies_scan_every_body_but_import_only_new_unique_bytes(
    world: World, monkeypatch: pytest.MonkeyPatch, new_body: bool
) -> None:
    laptop = world.clone("laptop")
    old = "already stored evidence\\n" * 128
    fresh = b"new independent evidence\\n" * 128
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
        assert imported[0].count(b"blob\\n") == 1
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
    laptop.write(".cache/evidence.txt", "must remain recoverable\\n")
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
    assert laptop.cache("evidence.txt").read_bytes() == b"must remain recoverable\\n"
    assert not [call for call in laptop.runner.calls if sync.git_subcommand(call) == "fast-import"]
'''
test += addition
for name, text in zip(names, (source, test), strict=True):
    path = out / 'files' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))
baseline = out / 'baseline-tests-v1.py'
baseline.write_bytes(addition.encode('utf-8'))
pins = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in (*names, 'pyproject.toml', 'requirements.lock', 'requirements-dev.lock')}
(out / 'readonly-input-pins.json').write_bytes((json.dumps({'sha256': pins, 'no_base_content_read': True, 'observed_base_size_from_parent': 503116044}, indent=2) + '\n').encode('utf-8'))
print(json.dumps({'candidate_written': names, 'baseline_new_functions': [node.name for node in ast.parse(addition).body if isinstance(node, ast.FunctionDef)], 'pins': pins}))
