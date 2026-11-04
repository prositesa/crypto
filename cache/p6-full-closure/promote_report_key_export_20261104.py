from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tomllib

root = Path('C:/Users/NSDAA/CRYPTO')
work = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=work, text=True).strip() == 'eaf79375ab59376fef00f3dd34d872a9f8fad263'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=work)
sys.path[:0] = [str(work / 'src'), str(root / '.venv/Lib/site-packages')]
from trader.config import export, keys
assert Path(export.__file__).resolve() == (work / 'src/trader/config/export.py').resolve()
assert Path(keys.__file__).resolve() == (work / 'src/trader/config/keys.py').resolve()
target = work / 'config/settings/defaults.export.toml'
before = target.read_bytes()
after = export.render_defaults_toml().encode('utf-8')
old_config = tomllib.loads(before.decode('utf-8'))['config']
new_config = tomllib.loads(after.decode('utf-8'))['config']
assert 'exec.report_wait_ms' not in old_config
assert new_config == {**old_config, 'exec.report_wait_ms': 8000}
folder = root / '.cache/p6-full-closure/p5-report-wait-key-20261104/generated-defaults-repair'
folder.mkdir(exist_ok=True)
(folder / 'original-defaults.export.toml').write_bytes(before)
target.write_bytes(after)
proof = {'state': 'ACTUAL_REGISTRY_GENERATED_EXPORT_NATIVE_PENDING', 'source': 'eaf79375ab59376fef00f3dd34d872a9f8fad263', 'before_sha256': hashlib.sha256(before).hexdigest(), 'after_sha256': hashlib.sha256(after).hexdigest(), 'semantic_delta': {'exec.report_wait_ms': 8000}, 'all_other_generated_defaults_unchanged': True, 'inputs': 'Pure default_registry renderer only. No environment, bootstrap, stored settings or credential file loaded.'}
(folder / 'PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
path = work / 'docs/HANDOFF.md'
raw = path.read_bytes()
lines = raw.decode('utf-8').splitlines()
match = [i for i, line in enumerate(lines) if line.startswith('- **P5 E11 report-wait key CURRENT')]
assert len(match) == 1
lines[match[0]] = '- **P5 E11 report-wait key CURRENT (ROOT01a187fc / win-naji):** Actual44a key/8000H/typed tests source held. First focused config560 gives559 PASS/1 FAIL each platform: generated deferred table obsolete row (ARM9722/x869e72); exact row removed eaf/ARM only failed case1 PASS86c99, failed x86case pending. Actual pure registry renderer now regenerates defaults.export.toml; semantic delta EXACT exec.report_wait_ms=8000, all other defaults/code/tests unchanged, original export preserved. NEXT native only deferred rendering failure plus previously uncollected generated-export case, precise559 reuse; SAME final actual scope/gates/SIZE/main OPEN. No change to complete financial deadline or AI permission.'
assert path.read_bytes() == raw
path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
subprocess.run(['git', 'add', '--', 'config/settings/defaults.export.toml', 'docs/HANDOFF.md'], cwd=work, check=True)
subprocess.run(['git', 'commit', '-m', 'docs(config): regenerate defaults after report-wait key promotion'], cwd=work, check=True)
subprocess.run(['git', 'push', 'origin', 'HEAD'], cwd=work, check=True)
print(json.dumps(proof))
