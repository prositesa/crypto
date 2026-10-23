"""Archive then remove only stale unsafe worktree .git names from the local sync memo.

No source, remote history, filter, guard or archived data is deleted or weakened.
"""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
spec = importlib.util.spec_from_file_location('sync_base_repair', root / 'scripts/sync_state.py')
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
host = module.Host()
ctx = module.make_context(root, runner=host.runner, environ=host.environ, home=host.home,
                          system=host.system, create=False)
out = root / '.cache/continuation-20261024/sync-path-repair'
out.mkdir(exist_ok=True)
with module.held_lock(ctx, module.LOCK_WAIT_S):
    path = ctx.state_dir / module.BASE_FILE
    before = path.read_bytes()
    base = module.load_base(ctx)
    bad = sorted(key for key in set(base.entries) | set(base.stat) if module.unsafe_path(key))
    expected = {'cache/continuation-20261024/branches/' + name + '/.git'
                for name in ('kr1-risk', 'mv8-public')}
    assert bad and set(bad) <= expected, bad
    remote = module.read_remote(ctx)
    assert all(key not in remote.tree for key in bad), 'A remote unsafe entry needs separate review'
    backup = out / 'local-base-before-unsafe-memo-repair.json'
    assert not backup.exists()
    backup.write_bytes(before)
    assert backup.read_bytes() == before
    for key in bad:
        base.entries.pop(key, None)
        base.stat.pop(key, None)
    assert path.read_bytes() == before
    module.store_base(ctx, base)
    after = path.read_bytes()
    (out / 'result.json').write_text(json.dumps({
        'removed_local_memo_keys_only': bad,
        'original_backup': str(backup),
        'before_sha256': hashlib.sha256(before).hexdigest(),
        'after_sha256': hashlib.sha256(after).hexdigest(),
        'remote_contains_none_of_these': True,
        'source_guards_filters_unchanged': True,
    }, indent=2), encoding='utf-8')
    print('Archived original local sync memo; removed only', len(bad), 'stale unsafe memo names.')
