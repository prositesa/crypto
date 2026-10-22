"""Claim exact facts9 before actual edits; update existing HF/SAME2 in place."""
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
git = lambda *args: subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', *args], cwd=ROOT).decode().strip()
p = read(HERE / 'source-static-packet-v4.json')
assert sha(HERE / 'source-static-packet-v4.json') == '9a8b3acee6141dbc11e20866baa6a4c7df82b20aa3d9ea531b8ff372365d4de9'
assert sha(HERE / 'source-static-completed-root-review-v1.json') == 'f7c8f09b1f6ccac5f54573789c9873398f86aea0fb786eb4306e1deb4e74c39f'
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == '372e13de' + git('rev-parse', 'HEAD')[8:]
assert not git('status', '--porcelain')
for rel, digest in p['preimage_pins'].items(): assert sha(ROOT / rel) == digest
for rel in set(p['candidate_pins']) - set(p['preimage_pins']): assert not (ROOT / rel).exists()
out = HERE / 'actual9-pre-adoption-root-claim-v1.json'
assert not out.exists()
out.write_bytes((json.dumps({
    'status': 'ROOT_EXACT_ACTUAL9_CLAIM_BEFORE_ANY_PRODUCT_EDITS',
    'machine_session': 'win-naji / root Codex01a16039-a535-7ca0-9f5f-3036fa31388a',
    'head_before_claim': git('rev-parse', 'HEAD'), 'source_static_packet_sha256': sha(HERE / 'source-static-packet-v4.json'),
    'root_source_static_sha256': sha(HERE / 'source-static-completed-root-review-v1.json'),
    'preimages7': p['preimage_pins'], 'candidate9': p['candidate_pins'],
    'adoption_requires': ['Different peer source/static closure', 'Commit and ordinary sync of this HF/SAME2 claim before actual copy'],
    'scope': 'Supplied unqualified body/page historical facts; no admin/native-clock-lineage/current/UTC/sourcefamily/CAS authority. Original public methods, endpoint limits, gate/ledger and risk limits preserved.',
    'validation': 'Fresh normal Linux focused exact40 new cases plus justified affected regressions and architecture checks; dual completed audits before edits; ordinary whole gate after focused GREEN. FullR11 remains incomplete.'}, indent=2) + '\n').encode())

hf = ROOT / 'docs/HANDOFF.md'
raw = hf.read_bytes()
marker = b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert raw.count(marker) == 1
entry = '''

- 2026-10-22 09:46 Riyadh SAME win-naji/Codex01a16039 EXACT ACTUAL9 CLAIM.
  Whole2 bounded acceptance closed in372e13de+SYNC0(up4/down0/conflict0);
  fullR11 incomplete. Funding FACTS9 packet9a8b3ace/rootf7c8f09b CLOSED source/
  static only, independent peer pending. Exact preimages7/candidates9 in
  coin-m-funding-knowledge-foundation-v1/actual9-pre-adoption-root-claim-v1.json.
  Actual6production: transport model/httpx2_collect/stdlib_collect, ReadClient,
  BinanceMarketClient, domain funding_history; NEW2tests response_observation/
  funding_history_observation; old market_client public-surface test only one
  added method. Original wholeAST inverse7 exact, NEW40 forecast/79asserts;
  Windows static Ruff9/format9/strict9 closure128 clear, original HYGscope6
  projection existing3/new0 (not actual architecture gate). Prior staticsREDs
  retained; rootauditorv1 pre-format-v3 assumptionSTOP retained/reviewer-onlyfix.
  Copy ONLY AFTER different peer source/static closes AND this claim commit+
  normal sync. Supplied K_body after immutable bytes availability/K_page after
  full accepted parse, same interpreted body SHA before budget mutations.
  Original metadata None stays unknown; no late stamp/retry/extraGET. KCF01
  provenance blocker retained, no admin/native/common-Clock/UTC/current/risk
  authority inferred from DTO/hash/numeric order. Financial/source sufficiency
  and all original limits remain. Exact old methods/venueguard/parser untouched.
  NEXT adopt9 then freeze actual982/SAME2/whole983 and normal focused Linux:
  NEW40 plus affected transport/read/market/domain and real architecture checks,
  stop on RED, root+independent audit before edits; one justified normal whole
  later. Durationprivate981 and heldauthprivate22 are distinct cache snapshots;
  their runtime guards must pin fresh actual HEAD/docs only at root release.
  Heldauth source/static peerdf1a2837 +root09362920 CLOSED; harness preparation
  NEW28+reader70 only. DurationARM four-group harness preparing, no execution.
  Root sole actual/HF/SAME2/git writer; no other active claim takeover/new lane.
'''.replace('\n', '\r\n').encode()
hf.write_bytes(raw.replace(marker, marker + entry, 1))

memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index = memory / 'MEMORY.md'; raw = index.read_bytes(); line = raw.splitlines(keepends=True)[0]
assert b'WHOLE2 GREEN24567' in line
ending = b'\r\n' if line.endswith(b'\r\n') else b'\n'
index.write_bytes(b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME WHOLE2 GREEN24567 accepted boundedly; exact funding FACTS9 pre-adoption claim published next, peer pending. Duration ARM RED retained; held-auth source paired closed (2026-10-22)' + ending + raw[len(line):])
topic = memory / 'project_ai-trader-desktop.md'; raw = topic.read_bytes()
assert b'SAME 2026-10-22 09:46 root01a16039' not in raw
topic.write_bytes(raw + b'\r\nSAME 2026-10-22 09:46 root01a16039 EXACTactual9CLAIM in existingHF+coin-m-funding-knowledge-foundation-v1/actual9-pre-adoption-root-claim-v1.json BEFOREsourceedits. Packet9a8b3ace/rootf7c8f09b source/staticsCLOSED/peerpending; original7inverseASTexact, NEW40forecast/79asserts only. Commit+normalSYNCclaim anddifferentpeerreview BEFOREadopt6prod+NEW2tests+oldsurface1. KCF01 native/commonClockprovenance unresolved/noadmin/current/UTC/sourcefamily/CASauthority. Same immutable interpreted body SHA/precallbacksnapshot, Kbodyavailability/Kpageacceptedparsefacts; originalNoneunknown/limits/gate/ledgerintact. NEXTadopt9 actual982/SAME2/whole983 freeze, focusedNEW40+affectedregressions+realarchitecture dualaudit thenONEjustifiedwhole. Whole2boundedaccepted/fullR11incomplete. Heldauthroot09362920+peerdf1a2837closed sourceonly/98harnesspreparing; durationARMsplit43+4xA/Bharnesspreparing preserving47/300perprocess/product5s/source981. No runtimes granted yet; rootsoleactual/main/samecheckout/memory.\r\n')
print(json.dumps({'claim': str(out), 'sha256': sha(out), 'exact_files': len(p['candidate_pins'])}))
