from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
J = Q / 'native-paper-entry-preflight-v1/machine-journal-v1'
N = Q / 'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
W = R / '.claude/worktrees/p5-paper-primary-journal'
HEAD = 'dbe46842bc0cdd140511a66fdea396d096869570'
PGHEAD = '6dd5f6d197c138da8b25cf8eb3b7b303ac04eabf'
LABEL = 'ROOT-JOURNAL-MODEL6-DBE-ARM'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

def save(p, value):
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')

assert git(W, 'rev-parse', 'HEAD') == HEAD and not git(W, 'status', '--porcelain')
assert git(W, 'diff', '--name-only', PGHEAD, HEAD) == 'docs/HANDOFF.md'
pgp = J / ('union-v1/PREGATE_' + PGHEAD + '_RECEIPT.json')
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['returncode'] == 0 and pg['source_identity'] and pg['clean_before'] and pg['clean_after']
assert pg['head_before'] == pg['head_after'] == PGHEAD
assert pg['all12_sources_before'] == pg['all12_sources_after']
for f, digest in pg['all12_sources_after'].items():
    assert sha(W / f) == digest
assert sha(Path(pg['log'])) == pg['log_sha256']
subject = 'tests/unit/risk/test_native_paper_journal_kernel.py'
assert sha(W / subject) == 'e1da68e78ca791672ea70c381eed10b37840dc60bf3d828a9ac0930543e696ff'
scope = json.loads((J / 'JOURNAL_CHAIN_SOURCE_CHECKPOINT.json').read_text(encoding='utf-8'))['literal_scope']
selected = [s for s in scope if s['selector'].startswith(subject + '::')]
assert sum(s['literal_cases'] for s in selected) == 6
module = ast.parse((W / subject).read_text(encoding='utf-8'))
for s in selected:
    assert any(isinstance(n, ast.FunctionDef) and n.name == s['selector'].split('::')[1] for n in module.body)
rp = R / '.cache/integration/receipts/ROOT-SYSTEMCLOCK-N1-8EB-ARM.json'
rec = json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit'] == 1 and rec['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = Path(rec['worktree']) / '.cache/linux-gate/ROOT-SYSTEMCLOCK-N1-8EB-ARM/run-0001/router-pytest-A.log'
copy = R / '.cache/integration/receipts/ROOT-SYSTEMCLOCK-N1-8EB-ARM.router.log'
copy.write_bytes(raw.read_bytes())
report = json.loads(next(s.removeprefix('LINUX-GATE-RESULT ') for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] and report['steps']['pytest-A']['report']['outcomes'] == {'failed': 1}
save(N / 'ROOT_N1_MANUAL_HELPER_RED.json', {'grade': 'ACTUAL_N1_FIXTURE_MANUALCLOCK_CONTRADICTION_BEFORE_SUBJECT', 'receipt_sha256': sha(rp), 'raw_sha256': sha(copy), 'report': report, 'cause': 'Original actual_peer_material in test_runtime_inputs line780 is explicitly ManualClock-only; new SystemClock fixture called it. Original helper/assertion must stay exact; Recon owns explicit new real-clock fixture closure using original typed codecs/peer inputs, not clock masquerade. Original 1s/30s/payload/assertion limits remain; no Source performance conclusion.'})
proof = J / 'ROOT_MODEL6_DBE_INPUTS.json'
save(proof, {'grade': 'PURE_MODEL6_FAILED_PLUS_UNCOLLECTED_RETRY_QUALIFIED', 'head': HEAD, 'pg_head': PGHEAD, 'pg_receipt_sha256': sha(pgp), 'source_hashes': pg['all12_sources_after'], 'scope': selected, 'review_reuse': 'Root original mathematical review plus E11 exact current model/body/source inverse. Read corrected _journal_data: genuine original P4 committed receipt/context via _entry_data then original Dispatch/_transition/_lifecycle_unit. All5 test bodies/oracles exact. No physical actor/ENTRY/JOURNAL/custody acceptance from this older source; later79ea concerns are outside these pure MODEL paths.', 'limits': 'Service8 unrun must qualify on corrected custody union; no passed controls replayed, no full gates/default/phase acceptance.'})
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO RECON/UID/E11/CLAUDE/ROOT: ActualSystemClockN1 8ebRED1/CLEAN26.38s beforeSubject at originalManualClock-only actual_peer_material line780; ROOT_N1_MANUAL_HELPER_RED SHA{sha(N / "ROOT_N1_MANUAL_HELPER_RED.json")}. Recon owns complete NEWrealclockfixture callclosure contract repair, originalhelper/assert/113+116/1s/30s unchanged; no clockmasquerade or Sourceperfverdict. START ONLY {LABEL} failed+uncollected pureMODEL6 on exactclean dbe now; sourceinput ROOT_MODEL6_DBE_INPUTS SHA{sha(proof)}, PG6dd171GREEN withHF-onlydbe andall12bytes held; originalP4 receipts/math/inverse reviewed. Physicalcustodyknownissue notaccepted fromolderdbe; service8 waits actualcorrectedunion. UID currentquality/peer/socket diagnosis continues on disjointcontrolledW. Health38distinct/ARMtrain2857 retained; rawpriceE11/SI9Claude/fullgate/default/economic/release/full5/6OPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
lines = new.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i] = '| P5 E13/E17 native reconciliation runtime | ReconNEWrealclockfixture / Rootnative / win-naji; PR156DRAFT | N1 actualsetupRED1/CLEAN26.38s at originalManualClock-only peer helper; lexicalfix held but subject stillnotreached. Recon completeNEWrealclockfixture closure remedy, oldhelper/assert/113+116/1s/30s/product4404 exact. Priorpasses/failures retained; N1/scale/hostile/default/fullphase OPEN. |'
    if line.startswith('| Native PAPER actual admission and actor |'):
        lines[i] = '| Native PAPER actual admission and actor | UIDcontrolledfixture / Rootmodelnative / win-naji; PR164 | PureMODEL6 failed+uncollected on clean dbe STARTING, originalP4 receipts/helperinverse+PG171qualified; no physicalcustody acceptance fromoldsource. Service8 waits correctedunion. Controlled9e2a watch/history fixed but originalquality BOOK_SYNCING+CANDLES_MISSING/socket30 debt; UID causalpeer diagnostics. Economics/default/fullphase OPEN. |'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Preserve real-clock peer fixture failure and dispatch remaining model controls'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', *[s['selector'] for s in selected]], cwd=R, check=True)
