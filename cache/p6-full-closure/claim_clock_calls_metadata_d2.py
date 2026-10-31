from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/actual-clock-relay-native-v1/root-wrapper-v1/early-failure-diagnostic-v1'
TARGET = BASE / 'd2-calls-path-v1'
OUTPUT = ROOT / '.cache/clock-relay18c-d2'
RESULT = ROOT / '.cache/clock-relay18c-d/bound/P6-CLOCK-ROOT-DIAG-18c-early/result.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(RESULT) == 'd8a8c13b2989815709196e4fa88f4c609d3f6ef709e1579acbb26e9eb1d77234'
result = json.loads(RESULT.read_text(encoding='utf-8'))
assert result['exit'] == 1 and result['qualified'] is False and result['resources_held'] is True
assert result['diagnostic_captured'] is True and result['log_sha256'] == '8061ee3e5cff5c869c68397b9f2d64f5e356cab76748f7d37e36aa54bf68b489'
report = result['diagnostic_reports'][0]
assert [row['reason_code'] for row in report['failure']['chain']] == ['FIXTURE_CALLS_DIRECTORY_CHANGED', 'ACTUAL_HELPER_EXITED_BEFORE_READY']
assert all(row['stamp'] is None or row['stamp'][3:5] == [0, 0] for row in report['paths_before'] + report['paths_after'])
assert not OUTPUT.exists() and OUTPUT.resolve().is_relative_to((ROOT / '.cache').resolve())
TARGET.mkdir()
value = {
    'state': 'ROOT_CLAIMS_D2_FIFTH_NATIVE_PATH_BEFORE_CACHE_EDIT_NO_SOURCE_CHANGE',
    'owner': 'ROOT01a187fc / p6_core_invocation same owner / win-naji', 'PR': 48,
    'write_scope': [str(TARGET), str(OUTPUT)],
    'actual_D1': {'result_sha256': sha(RESULT), 'raw_sha256': result['log_sha256'],
        'qualified': False, 'exit': 1, 'diagnostic_captured': True, 'resources_source_ZIP_image_instrumentation_held': True,
        'raised': 'FIXTURE_CALLS_DIRECTORY_CHANGED', 'original_context': 'ACTUAL_HELPER_EXITED_BEFORE_READY',
        'GID_hypothesis': 'DISPROVED: four actual fixed paths UID/GID0 and intended modes. No fchown/fixture patch authorized.'},
    'candidate_only': 'Kernel _child_exec sets umask077 before helper exec. Source884f serve_forever validates brain711, creates fresh calls with mkdir711, immediately validates exact711 before lock/listen/ready. Restrictive umask can produce700. Actual calls mode not observed yet, so no confirmed production cause/repair.',
    'delta_only': 'Copy reviewed D1 diagnostic; append exactly /run/brain/calls to fixed DIAG_PATHS and exact typed/closed-schema/DATA predicates. Five fixed lstat records before/after only. All77reasoncodes/208Source ranges/4chain/8frames/64scan/no rawargs/errno/locals/str/repr/tracing and existingfourpath semantics remain unchanged. No new log reads, process introspection, source/identity/guard changes or cleanup repair.',
    'binding': 'Only fresh named short .cache/clock-relay18c-d2 copied validator/output lease; pure Source18c/bda/2031/ZIP6def/manifestdcfe unchanged. All original d/p/n/READY/report/longpartial exports remain immutable/preserved. No broad path allowance or dirty source reuse.',
    'V5': 'Retainedresource71c73/defaultRootcaps/netnone/4g/5/45/300/slotwait7200/privateRWrootfs/SRCRO/fullsource+ZIP+imagebeforeafter/noinstrument/FDprocessmount/onlyowned64IDcleanup unchanged; resource/driver/proof/passedconjunction and unrelatedhelperAST exact. Diagnostic remains nonzeroRED/qualifiedfalse/phaseReadyfalse on currentfailure; no acceptance fromfacts.',
    'checks_next': 'ScopedASTdelta/pins, typed5path schema/DATArejects/Ruff/format/strictjudge; immutableREADY/PREPARED then SAME integratedreview/Rootonce. Captureactualcalls mode, then any repair gets fresh narrow claim only if causally established. No authorNative/Docker/Git/HANDOFF/sourceoutsidecache/newagents. Negative remainsUNRUN/fullphase/SIZE/gates/merge/release/deployOPEN.'
}
(TARGET / 'CLAIM.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
pin = sha(TARGET / 'CLAIM.json')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'actualresult/causeremainsunknownuntilreceipt; qualified/phaseReady alwaysfalse, no positive/sourceauthority acceptance. Actualcause thenfreshrepairclaim/no dependentfallthrough.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'D1 actualcaptured d8a8c13b/raw8061ee3e exit1/resources+sourceZIPimageheld/qualifiedfalse: topFIXTURE_CALLS_DIRECTORY_CHANGED masksoriginal ACTUAL_HELPER_EXITED_BEFORE_READY; fourpaths0:0/modescorrect, GIDhypothesisDISPROVED/no fchown. Helperexitdeepercause stillunproven. Kernelumask077+freshcalls.mkdir711+exact711guard isnextcandidate; actualcallsmodeunmeasured. NEWD2 fifthpath-only claim' + pin[:12] + ' BEFOREedit authorACTIVE newshort-d2; allD1/p/n/source/V5guardsheld, no rawlogs orproductionpatch. NEXT Ready/peer/Rootonce actualcallsmetadata, causalproofthenfreshrepairclaim/no dependentfallthrough.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'ROOTfirstdiagnosticclaimedba4f441a1a49/nativepending; qualifiedfalse/negativeUNRUN.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'D1 captured d8a8/raw8061 helperexitbeforeREADY/cleanupmasked, GIDdisproved; qualifiedfalse/negativeUNRUN. D2onlycallsmetadata claim' + pin[:12] + '/short-d2 authorACTIVE; no sourcefixbeforeproof.')
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): preserve diagnostic facts and claim exact calls metadata'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin, 'output': str(OUTPUT)}))
