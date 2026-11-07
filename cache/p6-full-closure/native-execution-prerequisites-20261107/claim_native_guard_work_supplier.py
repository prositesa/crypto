from pathlib import Path
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
paths = ['src/trader/execution/guard.py', 'tests/unit/execution/test_guard_jobs.py']
base = '5eb1e9fc114c592620e4d002cfe865f5cf098953'
for name in paths:
    subprocess.run(['git', 'cat-file', '-e', base + ':' + name], cwd=ROOT, check=True)
claim = {
    'owner': 'UID source / P6 native consumer / Root review / win-naji; SAME PR134',
    'effective_scope': 'P5 E13/E17 actual Guard lifecycle supplier for complete native local-work census, not a new authorization gate',
    'verified_paths': paths, 'base': base,
    'source_gap': 'Actual Guard.run_due removes all due jobs from queue before awaiting _run; pending()==() cannot prove absence. Uncertain BaseException cancellation bypasses original Exception boundary. This is source-backed missing custody proof, not a measured deployed failure.',
    'producer_goal': 'Observe original actual queued/due/in-flight/uncertain jobs and their real task/lifetime while preserving all original scheduling/effects/exceptions. Retain active batch before first await, so popped remaining jobs cannot disappear on cancellation. Genuine completion may retire only genuinely completed work; uncertain/canceled/late work remains visible/held until original owned recovery/lifetime resolves it.',
    'consumer': 'P6 binds actual concrete Guard, queue/Clock/desk/writer/native methods/aggregate bundle, plus all existing native retained/SQL obligations; metadata alone never proves restoration. Missing/foreign/late native owner remains PENDING.',
    'preserve': ['pending() existing meaning', 'original run_due/_run effects, retry/failure rules and cancellation propagation', 'all original assertions', 'wire/schema/registry/permissions/slot/approved envelopes and Guard thresholds', 'no ready boolean or clear-debt API', 'no additional pool/task producer or fake Guard'],
    'workflow': 'Branch claim before source; inspect actual full consumed Guard lifecycle and hardening anchors. No function move/split without actual H1-H5. Current source methods/import/affected controls and one independent review before same134 integration; no repeated unchanged GREEN or whole acceptance claim.',
    'required_controls': 'Actual due queue empty while original _run is blocked still exposes work; pending batch preserved on genuine cancellation/exception; exact successful retirement/retry behavior and no duplicated effects. Native tests use real original owner and meaningful cancellation/retirement, no callback boolean as authority.',
    'coordination': 'Current HANDOFF hardening H1-H5 source deliveries are merged; no active Claude guard.py/test_guard_jobs lease found in main. UID owns these new two exact paths, P6 keeps native consumer/publisher. No other source lease implied.',
    'host': 'Claude TRAIN6C priority, Root total2 slots; coordinate before dispatch. No fullgate/phase acceptance.',
}
(Q / 'NATIVE_GUARD_WORK_SUPPLIER_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
body = ('CLAIM BEFORE SOURCE: UID owns ONLY actual guard.py +WHOLE test_guard_jobs.py for original-owned work census; P6 keeps native consumer/complete publisher. Paths exist on5eb1e9fc and current main hardening deliveries are merged, no active Claude lease found. '
        'Source-backed gap: original run_due pops all due jobs before await; pending()==() misses active/remaining work, cancellation is uncertain. Track genuine queued/due/active/uncertain original work and actual task/lifetime without changing scheduling/effects/Exception/cancellation behavior or pending meaning. '
        'No ready/clear-debt API, new pool/Guard/permission/threshold/wire/schema. P6 must bind actual bundle/repair Guards and all native retained/SQL obligations; missing/foreign remains PENDING. '
        'Branch claim/full consumed preflight before source; no function move absent actual H1-H5, old assertions preserved. Current meaningful native controls and one integrated independent review before samePR134 delivery. '
        'Exact NATIVE_GUARD_WORK_SUPPLIER_CLAIM.json; no fullgate/phase acceptance, Root temporary2slots/ClaudeTRAIN6C priority.')
path = ROOT / 'docs/HANDOFF.md'
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT) == b''
prior = path.read_bytes()
text = prior.decode('utf-8')
anchor = '## Now (current entries only)\n\n'
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor) == text.count(table) == 1
text = text.replace(anchor, anchor + '- **P5 native Guard work supplier CURRENT:** ' + body + '\n', 1)
text = text.replace(table, table + '| P5 native Guard work supplier | UID source / P6 native consumer / Root review / win-naji | ' + body + ' |\n', 1)
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: claim original Guard work custody supplier for native reconciliation'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=ROOT, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/main'], cwd=ROOT, text=True).split()[0] == head
print(head)
