"""Complete the root-only placeholder after a zero-container prelaunch refusal."""
import hashlib
import json
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; R = Path('C:/Users/NSDAA/CRYPTO')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
old = H / 'runtime-root-release-v2.json'
assert sha(old) == 'f66ed32c0f787be59449487f20370c62d66fd0af3ac28610fe7ee901dff4457c'
r = load(old)
assert r['preparation_packet_sha256'] == 'ROOT_MUST_PIN_FINAL_PREPARATION_PACKET'
assert sha(H / 'preparation-packet-v2.json') == '358cba7551abcee67d9baca8e3508d373b1c82362c1d2b7b47f31027e64073bd'
g = load(Path(r['actual_guard_path']))
assert sha(Path(r['actual_guard_path'])) == r['actual_guard_sha256']
assert all(sha(R / n) == d for n, d in g['actual_source_pins'].items()) and len(g['actual_source_pins']) == 983
assert all(sha(Path(n)) == d for n, d in g['shared_memory_pins'].items())
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == g['head'] and not git('status', '--porcelain')
r['preparation_packet_sha256'] = sha(H / 'preparation-packet-v2.json')
r['root_prelaunch_STOP_preserved'] = {'release_sha256': sha(old), 'reason': 'Root copied the template final-packet placeholder without filling it. Original host rejected before START/epoch/container; no functional case executed. Fill only the verified current packet pin, retain source/host/plan/guards/old release.', 'containers_started': 0, 'functional_case_retry': False}
out = H / 'runtime-root-release-v2-attempt2.json'; assert not out.exists()
out.write_bytes((json.dumps(r, indent=2) + '\n').encode())
print(json.dumps({'release_sha256': sha(out), 'guard_sha256': r['actual_guard_sha256'], 'original_prelaunch_refusal_preserved': True}))
