"""Cache-only concrete post-teardown metric revision; no project imports."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
path = 'src/trader/admin/ctl/risk_wiring.py'
live = root / '.claude/worktrees/codex-phase4-integration' / path
before = live.read_bytes()
assert hashlib.sha256(before).hexdigest() == 'a4891dd0e55029bf90e6a87742f46c6e1aea03a85ac047d52daad845c672eb6b'
source = before.decode('utf-8')
changes = [
    ('from dataclasses import dataclass\n', 'from dataclasses import dataclass, replace\n'),
    ('                return await self._preview(request, settings, runtime, pool, source, inputs)\n', '                result = await self._preview(request, settings, runtime, pool, source, inputs)\n'),
    ('            finally:\n                await hub.stop()\n\n    async def _preview(', '            finally:\n                await hub.stop()\n        return replace(result, used_request_weight=pool.lifetime_charged_weight)\n\n    async def _preview('),
    ('            used_request_weight=pool.snapshot().own_in_window,\n', '            used_request_weight=pool.lifetime_charged_weight,\n'),
]
for old, new in changes:
    assert source.count(old) == 1
    source = source.replace(old, new, 1)
ast.parse(source)
out = Path(__file__).resolve().parent / 'lifetime-consumer-proposal'
out.mkdir(exist_ok=True)
(out / 'risk_wiring.py').write_text(source, encoding='utf-8', newline='')
patch = ''.join(difflib.unified_diff(before.decode().splitlines(keepends=True), source.splitlines(keepends=True), fromfile='a/' + path, tofile='b/' + path))
(out / 'minimal.patch').write_text(patch, encoding='utf-8', newline='')
receipt = {'status': 'CACHE_ONLY_PENDING_TRACKED_APPLICATION', 'path': path, 'before_sha256': hashlib.sha256(before).hexdigest(), 'proposed_sha256': hashlib.sha256(source.encode()).hexdigest(), 'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(), 'property_source_sha256': 'fa6773b0d5305a6834f6ec080871bcb4fffac68e4983ccd4fc8f9c369478c864', 'capture': 'after successful preview, hub.stop finally, and resources async context exit', 'reason': 'native stop waits for stream close before cancelling REST child tasks; pre-stop capture cannot cover all admissions', 'failure_behavior': 'no result if preview, stop or resource teardown raises; original CLI4 behavior retained', 'quota_clock_or_Snapshot_changes': False, 'test_network_or_project_import_execution': 0}
(out / 'review.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps(receipt))
