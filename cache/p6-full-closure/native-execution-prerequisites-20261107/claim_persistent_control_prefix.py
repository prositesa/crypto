from pathlib import Path
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
claim = {
    'owner': 'E11 source / Root nonauthor review / win-naji; SAME PR142',
    'actual_failure': {'source': 'f594cd6b220d7cad713e6100f7a83b4bfed95eee', 'outcome': 'RED1 actual restore/live/audit delta (True,True,1)', 'raw_log_sha256': '7c63e25fe57e209312e817cd50cf57593164096d804a17842ac516cea318c2a7'},
    'effective_scope': 'P5 E16 and AM3 persistent voiding across restart. Existing new19 guard remains valid bounded; recovered-clock concern affects both old strict/new structural decoders, not a train regression. Native global restore supplier remains unimplemented.',
    'source_lease': [
        'src/trader/sys/control/authority.py (actual owned history prefix binding on grants/restores; preserve metadata/status/RLock/lifetime and venue-only scope)',
        'src/trader/sys/service/control_fallback.py (real verified fallback prefix snapshot/compare producer)',
        'src/trader/sys/service/control_fallback_files.py (only minimal same-held verified prefix/suffix exposure if actual existing API is insufficient)',
        'src/trader/sys/service/admin_wiring.py (only actual committed control grant/prefix companion if needed; original Admin first-audit semantics stay exact)',
        'tests/unit/control/test_authority.py (WHOLE)',
        'tests/unit/control/support.py (WHOLE declared DATA fixture companion)',
        'tests/unit/service/test_control_runtime.py (WHOLE)',
        'tests/unit/service/test_admin_live_status.py (ONLY genuine grant/restore fixture companion if original direct-mint fixture cannot supply committed prefix; all assertions/read algorithms unchanged)',
    ],
    'producer': 'Reuse actual fully verified ControlFiles/ControlFallback head/seq/hash and original EJ/native custody; no invented prefix or generation. Bind exact observed native prefix to actual committed authorization grant before RAM permission; authenticate the matching own grant on restore. Derive exact schema/API from current source before edits and record it; ask Root only for a genuinely additional path.',
    'semantics': 'A global reducing event physically AFTER that bound prefix voids the prior authorization regardless of UTC/anonymous IDs; a genuinely later HUMAN grant may bind the existing older prefix. Preserve venue-only effects. Missing/unknown/torn/replaced/legacy-unbound histories stay HELD, no silent conversion or favourable legacy default.',
    'concurrency': 'Preserve actual fallback/EJ lock order; never hold fallback/global file locks across unbounded DB waits or block the emergency STOP path. Revalidate actual prefix/committed grant and current lifetime before RAM permission; unknown commit or changed source never yields permission. Retain all physical work and existing Store/key retirement.',
    'preserve': 'Structural historical decoder/write future bounds, all note bytes/timestamps/history, original dispatch records/v1 wire/peer/allowlist/slot/KeyManager/SI9 boundaries, no host clock or router action, no manufactured E13 recoveryPassed.',
    'source_discipline': 'No function move/split without actual required H1-H5 qualification. Add narrow explicit calls/data APIs; preserve original checks inline and keep old failures. Qualify genuinely affected grant/status/restore inputs and old assertions. No whole-gate release while TRAIN6C owns priority; Root max2 slots.',
    'required_controls': 'Actual native grant300/physicalSTOP200/reopen400 now held with no extra grant; older note then newer real HUMAN grant succeeds; truncation/replacement/foreign prefix, malformed/missing/legacy witness, corruption/unknown commit, Stop during grant and physical retirement all held. Reuse current19/status passes only where actual inputs remain equivalent; no fresh aggregate pass claim.',
    'not_accepted': 'No deployed exploit claim. No complete E16/default native recovery/factory or wholephase acceptance from this producer alone.',
}
(Q / 'PERSISTENT_CONTROL_PREFIX_PRODUCER_CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
body = ('CLAIM BEFORE SOURCE: E11 continues SAME142 actual recovered-clock RED1 onf594, raw7c63e25f, restore/live/audit delta(True,True,1), all source/ZIP/image/physical guardsheld/CID0. '
        'Own exact producer/consumer paths in PERSISTENT_CONTROL_PREFIX_PRODUCER_CLAIM.json: authority, control_fallback, minimal control_fallback_files/admin_wiring companion and named whole tests/support; optional direct-mint read fixture companion preserves assertions. '
        'Reuse actual verified native fallback prefix and actual committed own grant, then classify physically later global reducing rows independently of UTC. Genuinely newer HUMAN may bind old prefix; unknown/torn/foreign/legacy-unbound HELD. '
        'No invented native epoch/approval, timestamp rewrite, DB/schema/wire/peer/slot change or synthetic E13. Preserve current structural decoder/write bounds/status/RLock/lifetime/venue scope; no fallback file lock across unbounded DB wait or emergency STOP blockage. '
        'Exact actual format/API/lock order is recorded before implementation; all meaningful source/native controls and independent integrated review required. Current19 remains bounded valid; full E16/native recovery supplier/default factory/phase5/6 OPEN. No fullgate released.')
path = ROOT / 'docs/HANDOFF.md'
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT) == b''
prior = path.read_bytes()
text = prior.decode('utf-8')
anchor = '## Now (current entries only)\n\n'
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor) == text.count(table) == 1
text = text.replace(anchor, anchor + '- **P5 persistent control-prefix producer CURRENT:** ' + body + '\n', 1)
text = text.replace(table, table + '| P5 persistent control-prefix producer | E11 source / Root review / win-naji | ' + body + ' |\n', 1)
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: claim genuine persisted control prefix after measured chronology failure'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=ROOT, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
assert subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/main'], cwd=ROOT, text=True).split()[0] == head
print(head)
