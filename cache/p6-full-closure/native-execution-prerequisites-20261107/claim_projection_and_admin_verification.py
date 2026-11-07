from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
CHECK = ROOT / '.cache/p6-full-closure/p5-admin-native-verification-20261107'
WORK = ROOT / '.claude/worktrees/p5-admin-native-verification'
BRANCH = 'codex/p5-admin-native-verification'
BASE = '1c24b221a'
SOURCE_Q = ROOT / '.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/admin-native-owner-binding-v1/safety-classification-remedy'

def git(work, *args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=work, encoding='utf-8').strip()

def commit(work, branch, message):
    for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', message], ['git', 'push', 'origin', branch]]:
        subprocess.run(args, cwd=work, check=True)
    head = git(work, 'rev-parse', 'HEAD')
    assert git(work, 'ls-remote', 'origin', 'refs/heads/' + branch).split()[0] == head
    return head

assert git(ROOT, 'status', '--porcelain') == '' and not WORK.exists()
base = git(ROOT, 'rev-parse', BASE)
ready = json.loads((SOURCE_Q / 'SOURCE_READY.json').read_text(encoding='utf-8'))
for name, row in ready['paths'].items():
    data = subprocess.check_output(['git', 'show', base + ':' + name], cwd=ROOT)
    assert hashlib.sha256(data).hexdigest() == row['sha256'], name
CHECK.mkdir(exist_ok=False)
selectors = (SOURCE_Q / 'SELECTORS.txt').read_text(encoding='utf-8').splitlines()
assert len(selectors) == 7 and all('[' not in s for s in selectors)
(CHECK / 'CLAIM.json').write_text(json.dumps({'owner': 'Root nonauthor review/FIRST15 verifier / UID author / win-naji', 'branch': BRANCH, 'base': base, 'source_fa631_four_paths_exact': ready['paths'], 'source_edit_lease': [], 'selectors': selectors, 'expected_cases': 15, 'reuse': 'status25+1 and writeprofile16+2 preserved, no replay; UID does not duplicate first15', 'same_PR': 134, 'phase_accepted': False}, indent=2) + '\n', encoding='utf-8')
projection = {
    'owner': 'UID producer + P6 native consumer, SAME PR134 / win-naji',
    'effective_scope': 'P5 E13/E17/AM4/AM5 and current actual once-consumed Binance read/config/position supplier; no new Domain/wire or remote GET',
    'UID_lease': ['src/trader/sys/service/runtime_inputs.py (NativeBinanceProjection only plus exact native caller)', 'tests/unit/service/test_runtime_inputs.py (whole, preserve old assertions)'],
    'P6_lease': ['src/trader/recon/recon.py (actual native pass plumbing only)', 'src/trader/sys/service/recon_runtime.py (actual native preparation/commit consumer)', 'tests/unit/recon/test_recon_fakebinance.py (whole)', 'tests/unit/service/test_native_recon_adoption.py (whole if actual consumer changes)'],
    'producer_API': 'NativeBinanceProjection.prepare_native(read, source) -> private opaque per-pass result; retained_facts(read, opaque) -> exact SAME AccountProjectionFacts once. Original facts(read) remains exact for legacy/simulation.',
    'data': 'ONE actual raw receipt conversion creates same original AccountProjectionFacts and complete joined tuple[VenuePosition,...]. Flat source rows remain actual rows; unknown nonflat joins use original same_read_position_config and remain held if unavailable. Never synthesize zeros or fields from a verdict.',
    'custody': 'Capture/revalidate exact actual producer/read/task/source/Store/financial/Clock. Source owns retained economic predecessor and actual writer transaction; projection result never supplies approval or a fresh root. Duplicate prepare, partial conversion retry, foreign read/task/source, consumed/revoked/unknown/late outcome refuse.',
    'lifetime': 'One opaque result retained through ONE actual physical native commit. No persistent generic cache. Only actual successful original transaction and current-owner revalidation returns same opaque result to original Recon task; retained_facts consumes once. Cancel/unknown/late keeps work/debt and does not account.update.',
    'architecture': 'Generic Recon carries opaque DATA via owned Recon protocol; it must not import service classes. Only actual service-side native publisher validates concrete producer/custody. No callback/DTO/ready flag as authority.',
    'required_controls': 'Actual same-pass consumed once, same facts object after commit, flat/nonflat row completeness, foreign/task/duplicate/revoked/partial and real cancel/retire controls; all previous source facts/read semantics remain.',
    'not_complete': 'Full ACK/fill/position/guard/protection/query publication and phase acceptance remain open. ACK-only never full adoption. QUERY receive time is original CapturedRead, never synthetic STREAM/current restamp.',
}
(Q / 'SAME_PASS_NATIVE_POSITION_BRIDGE_CLAIM.json').write_text(json.dumps(projection, indent=2) + '\n', encoding='utf-8')
history = {
    'owner': 'E11 / Root review, SAME PR142', 'basis': '227893f40c40c670464ae1bd258ec646410ecbaf',
    'lease': ['tests/unit/service/test_control_runtime.py (one new whole-module companion only)'],
    'case': 'Original physical grant300 then idless STOP200, reopen400 after UTC recovery; reuse actual native fixture and record real restore outcome/bytes/audit. Source-algebra concern applies to both oldstrict/newcodec, not a train regression or deployed reachability proof.',
    'purpose': 'One measured current API chronology baseline only. No production/source redesign or schema/wire edits authorized by this narrow claim; next persistent-prefix producer contract requires separate source claim.',
    'scope': 'Current19 remain bounded valid; full E16/global native recovery production supplier is still absent/open. Fixture recoveryPassedTrue is DATA, not E13 native proof.',
}
(Q / 'RECOVERED_CLOCK_HISTORY_CONTROL_CLAIM.json').write_text(json.dumps(history, indent=2) + '\n', encoding='utf-8')
projection_body = ('CLAIM BEFORE SOURCE: UID/P6 continue samePR134 with exact prepare_native(read,source)/retained_facts(read,opaque) per-pass ABI. UID owns NativeBinanceProjection in runtime_inputs +whole test_runtime_inputs; P6 owns native Recon pass plumbing/recon_runtime +whole existing recon/native adoption tests. '
                   'ONE actual raw receipt conversion retains SAME facts +full joined native position rows; original legacy facts exact, no new GET/Domain/wire. Source owns actual economic predecessor and FULL writer commit; opaque data is never approval/fresh root. '
                   'Same actual read/task/source/Store/financial/Clock, single preparation/consumption, no generic cache; canceled/unknown/revoked/late completion cannot account.update. Generic Recon imports no service class. '
                   'Exact source contract SAME_PASS_NATIVE_POSITION_BRIDGE_CLAIM.json; source/statics/native current controls before acceptance. Full query/fill/protection/default factory/phase OPEN.')
verify_body = ('Root takes nonauthor source review +FIRST15 exact Admin/Safety/native-public READ controls on UID source fa631 carried unchanged in sourcef51/doc1c24. Four frozen source hashes independently equal; current6file static+32 import contracts GREEN. '
               'Genuine absent native state stays publicREAD/STARTING; corrupt/partial/foreign failures revoke/halt, native LIVE creation awaits SAME physical Safety owner, private capture survives fallible FD close and physical retirement precedes Store/key disposal. '
               'Root isolates committed verification copy to avoid concurrent UID projection source edits. Seven literal selected functions produce15 cases (13changed/new +2earlierunrun/affected); source review/selector/source freeze before first LinuxB. '
               'No product/test edit lease, no status25+1 or profile16+2 replay. SamePR134; actual default aggregate/PAPER/currentARM/fullgates/phase acceptance OPEN. Evidence p5-admin-native-verification-20261107.')
history_body = ('Current227 guard actual causal sequence is complete: baseline unsafe2 RED4afa295d preserved; honest oldstrict2fileoverlay1 PASScb3c316f; currentnew19 strictPASSed83ab01 on227/2468/ZIP8005c623/allguardsheld/CID0. '
                'Root now claims one additional stored-history control in whole test_control_runtime for grant300 then physical STOP200 and reopen400; sourcealgebra is separate from future-now regression and not measured yet. '
                'Read-only report25de74ec finds no cross-sink prefix/generation bridge and no actual production global restore caller; fixture recoveryPassedTrue is DATA. No broad source/history redesign under this narrow test claim. '
                'Existing19 remains bounded valid; full E16 chronology/native recovery supplier and phase acceptance OPEN. RECOVERED_CLOCK_HISTORY_CONTROL_CLAIM.json.')
path = ROOT / 'docs/HANDOFF.md'
prior = path.read_bytes()
text = prior.decode('utf-8')
anchor = '## Now (current entries only)\n\n'
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor) == text.count(table) == 1
entries = [('P5 same-pass native position bridge', 'UID producer / P6 native consumer / Root review / win-naji', projection_body), ('P5 actual Admin source verification', 'Root nonauthor verifier / UID author / win-naji', verify_body), ('P5 recovered-clock history control', 'E11 / Root review / win-naji', history_body)]
for title, owner, body in entries:
    text = text.replace(anchor, anchor + '- **' + title + ' CURRENT:** ' + body + '\n', 1)
    text = text.replace(table, table + '| ' + title + ' | ' + owner + ' | ' + body + ' |\n', 1)
summary = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
assert text.count(summary) == 1
text = text.replace(summary, summary + '- إصلاح رفض سجل الصلاحيات المستقبلي نجح١٩ بعد إثبات السبب. Root استلم أول تحقق١٥ لربط Safety والقراءة الفعلية، وUID/P6 يكملان استعادة الحساب من نفس القراءة دون تكرارها. الإغلاق الكامل لـ٥ و٦ ما زال مفتوحًا.\n', 1)
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
main = commit(ROOT, 'main', 'docs: release same-pass native bridge and claim first real Admin verification')
subprocess.run(['git', 'worktree', 'add', '-b', BRANCH, str(WORK), base], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
path = WORK / 'docs/HANDOFF.md'
prior = path.read_bytes()
text = prior.decode('utf-8')
anchor = '## Now\n\n'
table = '| Task | Owner | Current status |\n| --- | --- | --- |\n'
assert text.count(anchor) == text.count(table) == 1
text = text.replace(anchor, anchor + '- **P5 actual Admin source verification CURRENT:** ' + verify_body + '\n', 1)
text = text.replace(table, table + '| P5 actual Admin source verification | Root nonauthor verifier / UID author / win-naji | ' + verify_body + ' |\n', 1)
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
head = commit(WORK, BRANCH, 'docs: claim isolated first Admin and Safety native verification')
assert git(WORK, 'diff', '--name-only', base, head) == 'docs/HANDOFF.md'
(CHECK / 'CLAIM_COMMIT.json').write_text(json.dumps({'main': main, 'head': head, 'base': base, 'branch': BRANCH}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'main': main, 'verification_head': head, 'new_position_ABI_claimed': True, 'recovered_clock_single_case_claimed': True}), flush=True)
