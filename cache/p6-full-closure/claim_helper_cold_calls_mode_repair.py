from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
SOURCE5 = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5'
TARGET = SOURCE5 / 'IR23-cold-calls-mode-v1'
NAME = 'deploy/router/brain_spawn_helper.py'
RESULT = ROOT / '.cache/clock-relay18c-d2/bound/P6-CLOCK-ROOT-DIAG2-18c-calls/result.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(RESULT) == '775e2ef7e12ac3a269b233e660ac7c809f59071dbafc7e2ceb69161d1759f314'
result = json.loads(RESULT.read_text(encoding='utf-8'))
assert result['qualified'] is False and result['exit'] == 1 and result['resources_held']
assert result['diagnostic_captured'] and result['source_zip_manifest_before_after_held']
report = result['diagnostic_reports'][0]
before = next(row for row in report['paths_before'] if row['path'] == '/run/brain/calls')
after = next(row for row in report['paths_after'] if row['path'] == '/run/brain/calls')
assert before == {'path': '/run/brain/calls', 'state': 'ABSENT', 'stamp': None}
assert after['state'] == 'DIRECTORY' and after['stamp'][2:5] == [16832, 0, 0]
assert [row['reason_code'] for row in report['failure']['chain']] == ['FIXTURE_CALLS_DIRECTORY_CHANGED', 'ACTUAL_HELPER_EXITED_BEFORE_READY']
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=WORK, encoding='utf-8').strip()
assert sha(WORK / NAME) == '884f72664d482a874d90b0f7fd162b7b4fcc05087448e7b60617ef939cc4d1f7'
TARGET.mkdir()
(TARGET / 'before-helper.py').write_bytes((WORK / NAME).read_bytes())
tree = ast.parse((WORK / NAME).read_text(encoding='utf-8'))
function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'serve_forever')
value = {
    'state': 'ROOT_IR23_ACTUAL_COLD_START_MODE_REPAIR_CLAIM_BEFORE_SOURCE_EDIT',
    'owner': 'ROOT01a187fc / p6_core_invocation author / win-naji', 'PR': 48,
    'base': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=WORK, encoding='utf-8').strip(),
    'finding': 'IR23/COLD-CALLS-DIRECTORY-UMASK', 'severity': 'MAJOR',
    'source_before_sha256': sha(WORK / NAME),
    'serve_forever_before_AST_sha256': hashlib.sha256(ast.dump(function, include_attributes=False).encode('utf-8')).hexdigest(),
    'actual_causal_evidence': {'D2_result_sha256': sha(RESULT), 'D2_raw_sha256': result['log_sha256'],
        'source': '18c626f10464b4ae83a642239598b9bf2eff711a', 'tracked': 2031,
        'zip': '6def5a03bf1284d7cce60e45ca2926bc882e16dc48067663a17bac8ccbca80b5',
        'mode': 'calls ABSENT->actualRoot0:GID0 DIRECTORY040700, sourceKernel child fixedumask077 beforeexec, helperserve mkdir0711 then exact0711_guard beforelock/listen/READY. No alternative creator inactualFixture/budget/wrapper path.',
        'failure': 'OriginalhelperexitBeforeReady masked by fixturecallsregistrationcleanup refusal. D1 disproved GID; no fchown warranted. Specific workerbirth causal_evidence_held staysfalse, not relabelled; fullrelay/Root/P0/phase not accepted.'},
    'write_scope': {'deploy/router/brain_spawn_helper.py': 'ONLY serve_forever successful NEW calls.mkdir branch; no other production definitions/helpers/imports/constants/schema changes.'},
    'required_repair': 'Only freshly-created calls directory: obtain nofollow CLOEXEC DIRECTORY FD, verify held/path exact native identity/fulltype/UIDGID0 against the just-created inode, fchmod that owned FD to existing literal _RUN_MODE0711, then verify held/path sameidentity/rootownership/exact0711 beforeclose. Keep following _directory(runs,0,_RUN_MODE) and existing-directory behavior exact. Do not chmod pre-existing path or follow symlink. No fchown/globalumask change/precreate/0711->0700 guard relaxation/newUID/cap/grant/budget/timer/nativeidentity replacement.',
    'proof': 'Entire helpermodule AST exact after restoring only successfulnewmkdirbranch; full oldserve remainder/oldtests/asserts/params/protocol/mode constants held. ScopedRuff no-cache/format/strictmypy +UTF8LF/AST/reservedrequest/pins, sourcecopy/READY. No ordinary mock test merely mirroring fchmod: unchanged actualuntraced fullcoldV5positive is meaningfulregression. If a focused behavior test is needed propose scope beforeedit.',
    'ROOT_companion_only': 'ROOT later updates ONLY literal helperSHA in newnative test _PINS and any exact required existing code/test pin found by boundedrg, underexplicitcompanionclaim; author doesnotedit other files. Same original two nativecontrol AST/hardening/observer/group source held. Frozen18c/D1/D2/p/n/cache receipts remainimmutable, no oldpositive reclassification.',
    'next': 'Author source/staticREADY no native/Docker/Git/HANDOFF/newagent. ROOTadopts/sourcepin/freeze/rebindstrictV5 and actualcoldpositive once; inspectthennegative onlyaftersharedstartupestablished. Independent samebatchreview carriedbeforemerge, requiredauthoritativegates/SIZEactualsplit/manualclassifier/SI925/verifiedmerge/release/deploy/target/P0/fullphaseOPEN.',
    'Gate71': 'Currentmain PR71 verified13db/Gate178b integration stillOPEN. Isolatedcausalrepair first keeps frozenfc59 for attributedcomponentproof, notcurrentwholegate/releasequalification. Ordinarymainimport+affectedarchitecture/sourceinputchecks required before authoritativefullgates/target/release; ClaudeownsGate, no edit here.',
    'effective_scope': 'ExistingPhase6 Linux IMAGE helperstartup/custody, BrainAMENDMENT6/SI4.7/nativeacceptance. ActualRED repair withinclaimedRoot6; no Phase5/Phase9 takeover/capability expansion, no credentials/paid/model/LIVE/RouterOS changes.'
}
(TARGET / 'CLAIM.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
pin = sha(TARGET / 'CLAIM.json')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'actualcallsmetadata pending/nonzeroqualifiedfalse notacceptance. Causalproofthenfreshrepairclaim/no dependentfallthrough.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'D2 actual775e2ef7/raw759b36ac captured-only/resources+sourceZIPheld/qualifiedfalse: freshcallsactual0:0/040700 vsrequired0711, originalhelperexitbeforeREADY. SourceKernel_child_exec077->helperserve mkdir711->exact711guard beforelock/listen/ready/noalternatecreator establishes MAJORIR23coldstartmodemismatch; specificworkerbirthcausal_evidence_held staysfalse/negativeUNRUN. NEWIR23sourceclaim' + pin[:12] + ' BEFOREedit authorACTIVE ONLYnewcreatedcalls branch inserve_forever: ownednofollowFDidentity/rootowner/exactfchmod711 andunchanged_directory guard/existingpathrefusal; no fchown/umask/0700allowance/prestage/timeout/capchange. ROOTlateronlyexacthelperSHAcompanion/freeze/rebindV5 thenactualcoldpositive. Gate71ordinaryimport/affectedchecks stillrequired beforefullgate/target/release; isolatedfc59componentproof notwholeacceptance.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'ROOTfirstnativeclaim3eff6d314850/pendingactualmetadata; no sourcefixbeforeproof.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'D2actual775e/raw759b provesfreshcalls700 underkernel077 vshelper711guard, coldstartupMAJORIR23; no positiveacceptance. Sourceclaim' + pin[:12] + ' BEFOREedit authorACTIVE serve_forever NEWdirFDfchmod711only/guardheld. ROOTpin/freeze/actualpositive next, negativeUNRUN.')
prefix = '- 2026-10-30 (ROOT الحالي'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = '- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): SI5 مندمجة؛ المتبقي من الخامسة ربط الميثاق والأذونات SI7 والتصدير المؤكد وتسلسله SI9. نجحت54حالة Core مع مراجعة مدخلات9سابقة، ضمن نطاقها المحدد. التشخيص الفعلي ثبت أن helper ينشئ calls بوضع0700 بينما فحصه يشترط0711؛ إصلاح الإنتاج محدد بالدليل الجديد فقط وضبطه عبر FD مع إبقاء فحص الأمان. لم تُقبل قناة الربط أو المرحلة بعد؛ البوابات وتقسيم SIZE والإصدار والنشر وقبول الراوتر متبقية.'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): claim causal cold helper directory mode repair'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin, 'source_before_sha256': sha(WORK / NAME)}))
