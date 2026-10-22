"""Record selected publication closure and independently check current HF/SAME2 blobs."""
import hashlib
import json
import subprocess
from pathlib import Path
R = Path('C:/Users/NSDAA/CRYPTO'); H = Path(__file__).resolve().parent
N = R / '.cache/p4-impl/R11/resume-20261019/native-quality-producer-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
digest = lambda raw: hashlib.sha256(raw).hexdigest()
load = lambda p: json.loads(p.read_bytes())
report = N / 'selected-final754-publication-independent-audit-linux-01a16039-v1.json'
assert sha(report) == '38e23af0d5aa2722cf15a1241c918ca7cbf57249375da203fba12c952e13da43'
a = load(report)
assert a['selected_count'] == 754 and a['raw_exact'] == 753 and a['canonical_LF_exact_and_raw_exactly_reconstructable'] == 1
assert a['unavailable'] == a['raw_mismatch'] == a['canonical_only_without_raw_proof'] == 0
assert sha(R / a['evidence_path']) == a['evidence_sha256'] == '83dbbb86a80fac6956abdc13bfc04eda1f1bc029b389082729aed37f681a6207'
main = '0729a0bf7c3498be3a2df227fe931a7a50222115'; state = '4e96ca2297b49c3c2b5bbd1731526cee9a992bb5'
git = lambda *args: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *args], cwd=R)
assert git('rev-parse', 'HEAD').decode().strip() == main and not git('status', '--porcelain').strip()
hf = R / 'docs/HANDOFF.md'; mem = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index, topic = mem / 'MEMORY.md', mem / 'project_ai-trader-desktop.md'
before = {str(p): sha(p) for p in [hf, index, topic]}
recipe = load(N / 'cohort-final-STOP-HF-raw-recovery-root-v1.json')
blob = git('show', main + ':docs/HANDOFF.md')
assert digest(blob) == recipe['canonical_LF_sha256']
restored = bytearray(blob)
for offset in reversed(recipe['CR_before_canonical_LF_offsets']): restored[offset:offset] = b'\r'
assert bytes(restored) == hf.read_bytes() and digest(restored) == recipe['raw_sha256']
memory_remote_hashes = {}
for p in [index, topic]:
 remote = git('show', state + ':claude-memory/' + p.name)
 assert digest(remote) == sha(p)
 memory_remote_hashes[p.name] = digest(remote)
text = hf.read_bytes().decode()
anchor = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '''

- 2026-10-22 FINAL selected-publication audit CLOSED, reuse without rerun.
  N/selected-final754-publication-independent-audit-linux-01a16039-v1.json
  =38e23af0/evidence83dbbb86: published immutable main0729a0bf/state4e96ca22,
  selected754=753RAW_EXACT+HF1canonicalLF/exactrawreconstructable;0missing/
  unexplainedmismatch. Historical95036+abac HFraw also reconstruct exactly.
  Root independently verified currentHF canonical+rawrecipe3408 and SAME2
  rawstate blobs, in addition to delegated full754audit. No memorycopies.
  Backgroundsync legitimately advancedstate8a32;4e96isancestor, audit is of
  pinnedpublishedsnapshot, NOTlatest/fullcache. Earlier metadataSTOPs retained,
  no producttest/blob-batch rerun. Code/whole24699/B8/finite/D results below
  unchanged. NEXT finalnormalSYNC publishes this ack and audit evidence;
  then successor continues SAME R11 from scannerSTOP32096 countermodel or
  BIRTH-HANDOFF01 custody barrier. No functional job remains running; reuse
  all closed gates/observations, no actualphase/Clock/LE/financial acceptance.
''', 1)
arabic = '## ملخص للمستخدم (Arabic summary for the user)'
assert text.count(arabic) == 1
text = text.replace(arabic, arabic + '\n\n- 2026-10-22: اكتمل تدقيق نشر754 ملفًا مختارًا إلى GitHub:753 مطابقة\n  حرفيًا وHANDOFF قابل للاستعادة الدقيقة؛ لا مفقود ضمن المجموعة.\n', 1)
first, rest = index.read_bytes().split(b'\n', 1)
newindex = first + b'; selected754 publication CLOSED38e2/83db (753raw+HFrecipe)' + b'\n' + rest
newtopic = topic.read_bytes() + b'\n\nFINAL selected754publication CLOSED: peer38e23af0/evidence83dbbb86 at immutablemain0729a0bf/state4e96ca22,753RAWEXACT+HF1canonicalLF/exactrawreconstructable/0missing0unexplainedmismatch; historical95036+abacHFraw recovered. Root independentlychecked currentHF canonical+recipe3408 and SAME2 rawstateblobs, not a second754scan. Backgroundstate8a32 descendant legitimate/no latest-fullcacheclaim; metadataSTOPs preserved/no product/blob rerun. NextfinalnormalSYNC publishes ack+report; SAME R11 successor nextscannerSTOP32096 orBIRTH-HANDOFF01custody, no functionaljobrunning/no repeatedclosedgates orphaseClockLEfinancialacceptance.\n'
assert all(sha(Path(p)) == value for p, value in before.items())
hf.write_bytes(text.encode()); index.write_bytes(newindex); topic.write_bytes(newtopic)
raw = hf.read_bytes(); canon = raw.replace(b'\r\n', b'\n'); assert b'\r' not in canon
offsets = []; i = ci = 0
while i < len(raw):
 if raw[i:i+2] == b'\r\n': offsets.append(ci); i += 1
 ci += 1; i += 1
rebuilt = bytearray(canon)
for offset in reversed(offsets): rebuilt[offset:offset] = b'\r'
assert bytes(rebuilt) == raw
rp = N / 'cohort-publication-ack-HF-raw-recovery-root-v1.json'; assert not rp.exists()
rp.write_bytes((json.dumps({'path': 'docs/HANDOFF.md', 'raw_sha256': sha(hf), 'canonical_LF_sha256': digest(canon),
 'raw_bytes': len(raw), 'CR_before_canonical_LF_offsets': offsets, 'exact_reconstruction_verified': True,
 'commit_join': 'Publication ack commit after main0729; final normalSYNC joins matching canonical blob. Audited754 snapshot stays immutable.'}, indent=2) + '\n').encode())
out = N / 'selected-final754-publication-root-join-and-ack-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_JOINED_SELECTED754_PUBLICATION_AND_RECORDED_CURRENT_HANDOFF',
 'peer_audit_sha256': sha(report), 'peer_evidence_sha256': a['evidence_sha256'],
 'scope': 'Peer full754 remote audit plus root independent3blobcheck and exact currentHF reconstruction; no second754 remote scan.',
 'root_checked_refs': {'main': main, 'state': state}, 'memory_remote_hashes_only': memory_remote_hashes,
 'HF_SAME2_after_pins': {str(p): sha(p) for p in [hf, index, topic]}, 'new_HF_recipe_path': str(rp), 'new_HF_recipe_sha256': sha(rp),
 'selected754_originalbytes_recoverable': True, 'latest_or_fullcache_completeness_claimed': False}, indent=2) + '\n').encode())
print(json.dumps({'root_join_sha256': sha(out), 'new_HF_recipe_sha256': sha(rp), 'changed': git('diff', '--name-only').decode().strip()}))
