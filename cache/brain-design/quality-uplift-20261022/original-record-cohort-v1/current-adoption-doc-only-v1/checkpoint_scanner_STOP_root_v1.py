"""Record the final source-only STOP before session publication, preserving prior checkpoint."""
import hashlib
import json
import subprocess
from pathlib import Path
R = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
D = R / '.cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1'
N = R / '.cache/p4-impl/R11/resume-20261019/native-quality-producer-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(D / 'scope-stream-cache2-v1/source-static-PREP-packet-worker-v1.json') == '32096a000bc161d1446443735b6efd3da8defa0774a19b5af4809791d9a5d455'
assert sha(D / 'scope-stream-cache2-v1/source-countermodel-and-preimage-review-worker-v1.json') == '7d8d9dbe999574c852a2c5be88415c2e5335f56112244c565de7812219885829'
git = lambda *a: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *a], cwd=R).decode().strip()
assert git('rev-parse', 'HEAD') == 'abac79a1468cd6814b31877ebfc161a104794862' and not git('status', '--porcelain')
hf = R / 'docs/HANDOFF.md'; mem = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index, topic = mem / 'MEMORY.md', mem / 'project_ai-trader-desktop.md'
before = {str(p): sha(p) for p in [hf, index, topic]}
text = hf.read_bytes().decode()
old = '''  Add folding complexity; no measuredcause. Cache-only bounded2 prototype
  under D/scope-stream-cache2-v1 was authorized PREPONLY, never actual edits/
  scanner imports/runtime/benchmarks; inspect its finalpacket or countermodel
  before any later source/static/functional grant. Preserve finding order,
  subclasses/dynamic aliases, all original laws/controls; no allowlist waiver.'''
new = '''  Add folding complexity; no measuredcause. Bounded2 PREP CLOSED STOP:
  D/scope-stream-cache2-v1/source-static-PREP-packet-worker-v1.json=32096a00,
  countermodel7d8d9dbe: same actual type can yield different ordered groups
  through custom __class__ and current ast alias donation. Source-inferred,
  unexecuted; no universal impossibility/latency claim. Exact2preimages saved,
  ZERO candidate/test edits/imports/statics/runtime/benchmarks. Do not adopt
  this type cache. NEXT a lawful alternative needs original semantic guards/
  callback-safe invalidation proof and separate review, no allowlist waiver.'''
assert text.count(old) == 1; text = text.replace(old, new, 1)
text = text.replace('scanner2cachePREPonly; KCFBIRTH-HANDOFF01open.', 'scanner2STOP32096(no candidate); KCFBIRTH-HANDOFF01open.', 1)
oldnext = '  SAME R11 from bounded scanner PREP or native birth-owner barrier, no phase'
assert text.count(oldnext) == 1
text = text.replace(oldnext, '  SAME R11 from scanner STOP countermodel or native birth-owner barrier, no phase', 1)
idx = index.read_bytes(); first, rest = idx.split(b'\n', 1)
assert b'scanner2PREP' in first
newindex = first.replace(b'scanner2PREP', b'scanner2STOP32096') + b'\n' + rest
newtopic = topic.read_bytes() + b'\n\nSAME final source-only update: D/scope-stream-cache2-v1/source-static-PREP-packet-worker-v1.json32096a00 +countermodel7d8d9dbe CLOSED STOP/UNACCEPTED. Same actual type/custom __class__/current ast alias donation can change ordered helper fields. Source-inferred not executed/universal impossibility/latencycause. Exact2preimages preserved, ZERO candidate/test edits/imports/statics/scanner/runtime/benchmark; never adopt proposed typecache. NEXT lawful alternative needs original-stock/callback-safe invalidation proof or retain original scanner, no law/allowlist/budget relaxation. Other whole24699/B8/finite/Dstage results unchanged.\n'
assert all(sha(Path(n)) == d for n, d in before.items())
hf.write_bytes(text.encode()); index.write_bytes(newindex); topic.write_bytes(newtopic)
raw = hf.read_bytes(); canon = raw.replace(b'\r\n', b'\n'); assert b'\r' not in canon
offsets = []; i = ci = 0
while i < len(raw):
 if raw[i:i+2] == b'\r\n': offsets.append(ci); i += 1
 ci += 1; i += 1
rebuilt = bytearray(canon)
for offset in reversed(offsets): rebuilt[offset:offset] = b'\r'
assert bytes(rebuilt) == raw
rp = N / 'cohort-final-STOP-HF-raw-recovery-root-v1.json'; assert not rp.exists()
rp.write_bytes((json.dumps({'path': 'docs/HANDOFF.md', 'raw_sha256': sha(hf), 'canonical_LF_sha256': hashlib.sha256(canon).hexdigest(),
 'raw_bytes': len(raw), 'CR_before_canonical_LF_offsets': offsets, 'exact_reconstruction_verified': True,
 'commit_join': 'Final normalSYNC publication audit binds matching canonical blob to final main commit. Earlier recipe binds abac79a1 pre-STOP bytes.'}, indent=2) + '\n').encode())
out = H / 'final-scanner-STOP-checkpoint-root-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'FINAL_SCANNER_STOP_RECORDED_NO_PRODUCT_CODE_CHANGE', 'parent_main': git('rev-parse', 'HEAD'),
 'HF_SAME2_after_pins': {str(p): sha(p) for p in [hf, index, topic]}, 'raw_HF_recipe_path': str(rp), 'raw_HF_recipe_sha256': sha(rp),
 'STOP_packet_sha256': '32096a000bc161d1446443735b6efd3da8defa0774a19b5af4809791d9a5d455'}, indent=2) + '\n').encode())
print(json.dumps({'checkpoint_sha256': sha(out), 'raw_HF_recipe_sha256': sha(rp), 'tracked_changed': git('diff', '--name-only')}))
