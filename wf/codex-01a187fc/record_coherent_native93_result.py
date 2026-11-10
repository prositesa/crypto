from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
O = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1').resolve()
assert O.is_relative_to(R.resolve())
O = Path('\\\\?\\' + str(O))
start = json.loads((O / 'ROOT_COHERENT_NATIVE93_START.json').read_text(encoding='utf-8'))
label = start['label']
receipts = R / '.cache/integration/receipts'
run = Path(start['worktree']) / '.cache/linux-gate' / label / 'run-0001'
receipt = json.loads((receipts / (label + '.json')).read_text(encoding='utf-8'))
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
assert receipt['before']['head'] == receipt['after']['head'] == start['head']
assert summary['complete'] and summary['router']['removed']
report = summary['steps']['pytest-A']['report']
assert report['outcomes'] == {'failed': 9, 'passed': 84} and len(report['failures']) == 9
groups = {
    'Domain': ('tests/unit/domain/test_checked_market_copy.py', 37),
    'Funding': ('tests/unit/service/test_paper_funding_cut_currentness.py', 40),
    'Default': ('tests/unit/service/test_default_paper_bootstrap.py', 15),
    'Service': ('tests/unit/service/test_native_paper_service.py', 1),
}
observed = {}
for key, (prefix, expected) in groups.items():
    failed = [row for row in report['failures'] if row['id'].startswith(prefix + '::')]
    observed[key] = {'passed': expected - len(failed), 'failed': len(failed), 'failed_selectors': [row['id'] for row in failed]}
assert sum(row['passed'] for row in observed.values()) == 84
for name, suffix in [('router-pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json'), ('router-result.json', '.native-result.json'), ('failures.json', '.failures.json'), ('observed-results.json', '.observed-results.json')]:
    raw = (run / name).read_bytes()
    dest = receipts / (label + suffix)
    if dest.exists():
        assert dest.read_bytes() == raw
    else:
        dest.write_bytes(raw)
result = {'status': 'ACTUAL_NATIVE84PASS9FAIL_NOT_QUALIFYING_OR_PHASE_ACCEPTANCE', 'head': start['head'], 'identity': receipt['identity'], 'removed': True, 'stage_seconds': summary['steps']['pytest-A']['seconds'], 'groups': observed, 'outcomes': report['outcomes'], 'raw_sha256': hashlib.sha256((run / 'router-pytest-A.log').read_bytes()).hexdigest(), 'causes_and_owners': {'Domain2': 'UID samecheckedcopy owner. Actual annotation change passed new class guard and constructor rejected later; do not weaken error oracle, measure virtual class annotations vs vars witness and fix before getter.', 'Funding2': 'E11 samefunding owner. Connection-name fixture StopIteration and unwritable type.__dict__ mutation; preserve intended adversary/control, no drop/skip.', 'Default4': 'Root owns test async Code-kind mismatch3 under -Werror and actual cancellation retirement path1. Read actual lifecycle before deciding product fix; no CancelledError suppression or false ready.', 'Service1': 'E11 exact failedframe causal diagnosis. PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE point452; different from old negative-age, no guessed calibration/horizon/Clock policy relaxation.'}, 'remaining': 'Failed9 only after measured fixes/new relevant controls and exact coherent inputs; old84 retained. No PRIMARY/result/nonemptyS9/default or full phase acceptance.'}
target = O / 'ROOT_ACTUAL_NATIVE93_RESULT.json'
assert not target.exists()
target.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {label} terminal271.5sstage/268.24spytest 84PASS9FAIL/CLEAN/source69f9 held/run removed; full raw/RESULT/native-result/failures/observed/receipt canonical, ROOT_ACTUAL_NATIVE93_RESULT.json binds groups. Domain35P2F(annotation guard misses actualclassannotation cache until ctor), Funding38P2F(connection fixture StopIteration/type.__dict__ unwritable), default11P4F(3plain-donorCode injectedintoasync originals under-Werror +1actualstartupCancel retirement), genuineService0P1F(ownedClockunavailable point452, not oldnegativeage). No whole93GREEN or PRIMARY/result/default/phase credit. UID resumes existing checkedcopy W exactcurrent69 ordinaryintegration then narrowlymeasured originalannotation beforegetter fix/newimplicit callback controls, original35 passes retained; E11 existingfundingW exactcurrent69 then2fixtures and genuineclockfailedframe diagnosis, Sourceclockfix onlymeasuredRootlease. Root owns currentconsumerW default4: preserveasync Codekind/closure metadata; inspect andrepair actual physicalPAPER drain handling before borrowedgraph disposal, no exception suppression. Allsamefixrules/ledger/claims/sourceproof/static before focusednativefailed9/newrelevant controls; NO84replay withoutchanged affectedinput concern. Nativequeue FREE. UID nonemptycofactor proposal57b152cf saved/readonlycomplete, no sourcelease yet.\n\nANSWER {stamp} TO CLAUDE: FULL independent RouteB4e83 source review OPEN2 report RECON_ROUTE_B_CURRENT_SOURCE_REVIEW.json SHA d351243b58781971a42640bc4509803723cb674914d69172b39e32ef43492b14. First preeffectO6ownershipfinding already1ef77d222 remains; SECONDactual U2 sbox _si9b_table_findings1439 collapses duplicate mountinfo destinations into dict, so an earlier foreign-source/mode /data/si-out row is hidden by later expected row and _si9b_mount_verdicts still(False,True). Reject duplicate destinations BEFOREmapping/lookup, retain full originaltable comparisons and add actual extra/stacked-row one-damage control+restoredgenuine positive. This is DATA judge gap, notmeasured product defect; Source/tool/native-retire final HOLD until bothfixed. Actual4e83 A/B2364P1approvedSI5skip/CLEAN independentlyverified, old5451RED retained; original16nativefunctions/49asserts/pin58d8 andalloldtoolprefixes held. Existing(e)/(f)/driver/renderedkit+cleanup obligations remainOPEN, prep continues within currentclaim; do not sendkit/useract before concreteRootreview. Rootordinarynative93 nowterminal/queueFREE, protectedwindowstillNOTopened.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
updates = {
    'P5 current PAPER consumer integration': ('Root01a187fc default4 / UID Domain2 / E11 Funding2+Service1 / win-naji', '69f9 actual93 terminal84PASS9FAIL/CLEAN271.5s/sourceheld/removed. Sameowners fix failed9 only/newrelevant controls; no84 replay. CurrentPGGREEN retained; no PRIMARY/result/nonempty/default/fullphase acceptance.'),
    'P5 checked terminal market copy': ('Root01a187fc / UID successor / win-naji', '69f9 actual35PASS2annotationFAIL/CLEAN. New class witness missed hidden annotations until ctor; UID measured metadata repair in existingcopy branch beforegetter, no error-oracle weakening. Sourcefreeze/static/failed2+newcallbackcontrols next; old35 held, performance/phase OPEN.'),
    'P5 funding issued-cut/current-root pairing (PR162/final train)': ('Root01a187fc / E11 successor / win-naji', '69f9 actual38PASS2fixtureFAIL/CLEAN; E11 fixes connection selection and legal native storage adversary. GenuineService1 nowOwnedClockUnavailable point452, exactfailedframe diagnosis before sourcelease; no policy/horizon/calibration guess. Old38 retained; fullphase OPEN.'),
}
lines = s.splitlines(keepends=True)
for title, (owner, state) in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(found) == 1
    lines[found[0]] = f'| {title} | {owner} | {state} |\n'
s = ''.join(lines)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Preserve actual coherent native outcomes and assign the nine remaining failures'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('ACTUAL_NATIVE93_SAVED', hashlib.sha256(target.read_bytes()).hexdigest(), json.dumps(observed))
