from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/IR23-cold-calls-mode-v1'
HELPER = 'deploy/router/brain_spawn_helper.py'
TEST = 'tests/unit/deploy/test_brain_clock_daemon_relay.py'
OLD = '884f72664d482a874d90b0f7fd162b7b4fcc05087448e7b60617ef939cc4d1f7'
NEW = '4b0d031e77bae4399aeb0e5a95604f4833f43e9d61e32a7eae64412eca4dd096'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


assert sha(BASE / 'READY.json') == '96168c14b1783269154bc5673950b8781a0eb4c7f60c150191831bf7f86261ab'
assert sha(WORK / HELPER) == NEW
assert sha(WORK / TEST) == 'bda59945e56725e85b42dd09e1e043b966b29aeed538bb38ac23af9e91669644'
ready = json.loads((BASE / 'READY.json').read_text(encoding='utf-8'))
for name, pin in ready['proof']['other_eight_native_source_test_pins_held'].items():
    assert sha(WORK / name) == pin, name
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=WORK, encoding='utf-8').splitlines() == [' M ' + HELPER]
assert not git('diff', '--cached', '--name-only')
claim_path = BASE / 'ROOT-companion-and-rebind-claim.json'
assert not claim_path.exists()
outputs = [ROOT / '.cache/clock-ir23-p', ROOT / '.cache/clock-ir23-n']
assert all(not value.exists() and value.resolve().is_relative_to((ROOT / '.cache').resolve()) for value in outputs)
claim_path.write_text(json.dumps({
    'state': 'ROOT_COMPANION_AND_CACHE_REBIND_CLAIM_BEFORE_PIN_EDIT',
    'owner': 'ROOT01a187fc / ROOTpin + p6_core_invocation cache-rebind author / win-naji', 'PR': 48,
    'source_claim': 'b31f70b270872def486524773af1b9b9ae01d592b6eea983a44da7ce0306f120',
    'ROOT_write_scope': {TEST: 'Only _PINS brain_spawn_helper.py literal884f->new4b0d; whole testAST restored by replacing that literal, both nativecontrolASTs unchanged.'},
    'cache_author_scope': [str(BASE / 'root-wrapper-rebind-v1'), *[str(value) for value in outputs]],
    'source': 'New committed Rootsource+companion freeze afterthisclaim, expected2031, exacthead/ZIP/manifest from actualRootfreeze later; no inventedbinding.',
    'binding_rules': 'Copy previouslyreviewed originalroot-wrapper-v1 POSITIVE/NEGATIVE strictV5 templates, not diagnosticvariant. Only new exacttwo output origins and actualnewhead/ZIP/manifest/Helper+testhash pins/stagehashes/controlkind/label bindings. Allresource71c73/typedpositive+negativejudges/worker/runcontrol/defaultcaps/netnone/4g/5/45/300/slotwait7200/privateRWrootfs/SRCRO/FDprocessmount/stagefull9/onlyowned64IDcleanup unchanged. No prestagecalls/cleanuprepair/fakefactory/authority/nativePID/pidfd replacement.',
    'native_order': 'Root actualcoldpositive first using identical nativecontrolAST, old18c/D1/D2/p/n/proofs remainimmutable RED/diagnostic onoriginalsource. Inspectactualpositive before separateworkerbirthnegative. Never upgradecleanup/datasamples/nativeSource review intoPASS. Authorprepare/statics only/no native/Git/HANDOFF/source otherthanRootpin.',
    'remaining': 'Sameintegratedsource/rebind review beforemerge, meaningfulRootnative and affectedexistingcoldhelper scope. Gate71ordinaryimport+affectedchecks beforeauthoritativewholegate/target/release; no Gateedit byRoot here. SIZEactualsplit/manualclassifier/SI925/fullfactory/roles/target/P0/phase/release/deployOPEN.'
}, indent=2) + '\n', encoding='utf-8')
pin = sha(claim_path)
test_path = WORK / TEST
original_test = test_path.read_bytes()
assert original_test.count(OLD.encode('ascii')) == 1
(BASE / 'before-native-test.py').write_bytes(original_test)
after_test = original_test.replace(OLD.encode('ascii'), NEW.encode('ascii'))
assert ast.dump(ast.parse(after_test.decode('utf-8').replace(NEW, OLD)), include_attributes=False) == ast.dump(ast.parse(original_test.decode('utf-8')), include_attributes=False)
assert test_path.read_bytes() == original_test
test_path.write_bytes(after_test)
adoption = BASE / 'ROOT-source-adoption.json'
assert not adoption.exists()
adoption.write_text(json.dumps({'state': 'ROOT_ADOPTS_IR23_SOURCE_STATIC_ONLY_NATIVE_UNRUN',
    'before_helper': OLD, 'after_helper': NEW, 'READY_sha256': sha(BASE / 'READY.json'),
    'companion_test_before_sha256': hashlib.sha256(original_test).hexdigest(), 'companion_test_after_sha256': sha(test_path),
    'whole_test_AST_exact_after_only_literal_restore': True,
    'both_original_native_controls_trace_reaper_and_otherproductionpins_held': True,
    'companion_claim_sha256': pin,
    'sourcechecks': 'AuthorwholehelperASTrestorecreatedbranch+Ruff/strictmypy/UTF8LF retained onimmutable9616; no threshold/assert/nativeguard changes. ActualD2mode775e/cause4b22 preserved, sourcefixnotnativequalifieduntilnewcoldrun.',
    'next': 'Rootcommit/freeze and newshortp/n rebind; actualcoldpositive once theninspect, no target/fullphaseacceptance.'}, indent=2) + '\n', encoding='utf-8')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'ROOTlateronlyexacthelperSHAcompanion/freeze/rebindV5 thenactualcoldpositive.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Sameactualcausereview4b22aa22/report14bcbe6a MAJORIR23OPEN. THIScommit Helper4b0d031e adoptedREADY96168c14/ROOT-source-adoption staticGREEN/wholeASToldbranchrestored; ROOTcompanionclaim' + pin[:12] + ' BEFOREpin updatesONLYnewtesthelperliteral884f->4b0d, wholeoldtestASTrestore/bothnativecontrols exact. No fchown/globalumask/existingpathmodechange. Newcacherebindlease short .cache/clock-ir23-p and-n, originalV5notdiagnostic/allguardsheld; exactactualheadZIP afterRootfreeze, sourcepeerp7reviewing. NEXT actualcoldpositive first afterfreeze/rebind, sourcefixstillnativeUNRUN/IR23notclosed.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'BEFOREedit authorACTIVE serve_forever NEWdirFDfchmod711only/guardheld. ROOTpin/freeze/actualpositive next, negativeUNRUN.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'SOURCE4b0d/READY9616 adoptedcreateddirFDfchmod711only/guardheld, ROOTtestSHAcompaniononly/newrebindclaim' + pin[:12] + '/shortp-n. NEXT actualfreeze/rebind/coldpositive, IR23stillOPEN/negativeUNRUN.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', HELPER, TEST, 'docs/HANDOFF.md'], ['commit', '-m', 'fix(p6): preserve required cold helper directory permissions'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'head': git('rev-parse', 'HEAD'), 'helper_sha256': NEW, 'test_sha256': sha(test_path), 'rebind_claim_sha256': pin, 'adoption_sha256': sha(adoption)}))
