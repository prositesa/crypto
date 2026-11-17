from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/c85-targets-standalone'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'pregate-next206-fast-fence-v1'
OLD = '2015603f9eef727cb1e6087806d398009a2ddb7e'
BR = 'claude/p6-router-targets-standalone'


def git(*args, data=None):
    return subprocess.run(['git', '-C', str(W), *args], input=data,
                          capture_output=True, check=True).stdout


def out(*args):
    return git(*args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


proposal = B / 'pregate-next-run-performance-proposal-v1/RESULT.json'
assert sha(proposal.read_bytes()) == 'fb9d9d02a0a862592031a2de02c5f3f731ba689b6d55f984a22839875d86d8a8'
assert out('rev-parse', 'HEAD') == OLD and out('symbolic-ref', '--short', 'HEAD') == BR
assert out('ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == OLD
assert out('rev-parse', 'origin/main') == '534302c05573c085b86f78b4ba46bd2aa327ba3b'
meta = git('ls-tree', '-r', '-z', OLD)
assert all(row.split(b'\t', 1)[0].split()[-1] != b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
           for row in meta.split(b'\0') if row)
hp = W / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert before == git('show', OLD + ':docs/HANDOFF.md')
assert not out('diff-index', '--cached', '--name-only', OLD, '--')
latest = git('show', 'f95addf59e41783dfe0ff7a659d806478beb956c:docs/HANDOFF.md')
lines = latest.decode('utf-8').splitlines()
stamp = datetime.datetime.now(datetime.UTC).isoformat()
claim = {'at': stamp, 'status': 'NEXT206_PRIVATE_FAST_FENCE_CLAIM_BEFORE_CODE',
         'owner': 'RootCodex01a1d35d-6f16 /p6_http_source author /p6_paired independent source review /win-naji',
         'proposal_sha256': sha(proposal.read_bytes()), 'authority': 'Root-P5 queue disposition directly authorizes separate NEXT206 fork from fb9d with exact same cadence/defaultscope/metadata/protected checks; user immediate5/6 selector goal.',
         'paths': ['src/pregate.py', 'src/fast_source_fence.py', 'src/historical_blob_fact.py unchanged', 'src/self_oracle_guard.py unchanged', 'SOURCE_POLICY.json', 'data5 unchanged', 'controls and evidence'],
         'scope': 'Separate ignored private fork only; original951/b566/d01/sharedtools/livePG203 source0a untouched. No product source change, runtime, projectPG, tests, native, gate or merge under source-preparation claim.',
         'metadata': 'Git-resolved worktree HEAD/symbolic-detached state/index/sharedindex origin loose+packedrefs/common metadata; same check before every reader. Missing/ref/readerror or unsupported splitindex/reftable HOLD or exact original fallback; preserve original Gitidentity/defaultmergebase begin+end. No credentials/configbody reads.',
         'provider': 'Original fixed publishedfact algorithm validate first+end; exact same fixed5 RAW bytes compared every fence, fail closed any change. Immutablefact only old7 digest/size; all other history/stale_of unchanged.',
         'forbidden': 'No cadence/scope/gate/defaultref/privacy waiver, no caller expectedmap, no protected7/name/alias body/stat/hash/materialization, no altering/rerunning/interruption of live203951.',
         'checks_before_adoption': 'Finite adversarial real public scratch controls for all drift/readfailure/ref storage cases, exact mainalgorithm inverse, independent source/control review, actual current206 defaultPG on one new frozen source cut.',
         'App_custody': 'P5 may claim current App/testApp caller-birthcustody extension now: no activeP6author; Core19 frozen packet held App/testApp/test_execution_runtime UNCHANGED/no physicaladoption. Do not overwrite futureP5 App changes.'}
E.mkdir(exist_ok=False)
raw = (json.dumps(claim, indent=2) + '\n').encode('utf-8')
(E / 'CLAIM.json').write_bytes(raw)
entry = (f'ANSWER {stamp} TO ROOT / CODEX-P5: PREGATE_HISTORY_FACT_SOURCE_POLICY CURRENT '
         f'ORIGINAL951_PG203_RUNNING_NEXT206_FAST_FENCE_CLAIM_BEFORE_CODE {sha(raw)} atB/pregate-next206-fast-fence-v1. '
         'Actual951 livePG203source0a/default534 unchanged/RUNNING, no terminalclaim. RootP5explicitlyreleasedseparateNEXT206forkproposal fb9d; '
         'Root+p6_http author/p6_paired nonauthorIR onlyignoredprivatecopy+fixeddata/controlsscope. Preserveeveryreaderfence/defaultscope/currentGitidentity+mergebase/stale_of/protectednameOID, '
         'Git-resolvedHEAD/index/originloose+packedmetadata RAW equality andfixed5providerRAW everyfence withoriginalalgorithmvalidatedfirst+end. '
         'Unsupportedrefstorage/splitindex/readfailure/missingref HOLD ororiginalfallback; no credentials/configbody/expectedmap/cadencewaiver. '
         'NEXT finiteadversarialpublicscratchcontrols+wholemaininverse/IR beforeactualnewsource206PG; no adoption/execution/phasecreditatclaim. '
         'P5App/testAppactualcallerbirthcustodyleaseRELEASED now: no activeP6author; Core19heldApp/testApp/testExecutionRuntimeunchanged/cacheonly; preserveallfutureP5edits.')
ids = [i for i, x in enumerate(lines) if x.startswith('ANSWER ') and 'PREGATE_HISTORY_FACT_SOURCE_POLICY CURRENT' in x]
assert len(ids) == 1
lines[ids[0]] = entry
ids = [i for i, x in enumerate(lines) if x.startswith('| P6 private pre-gate historical metadata fact policy |')]
assert len(ids) == 1
lines[ids[0]] = '| P6 private pre-gate historical metadata fact policy | Root+p6_http next206fork author /p6_paired independentIR /Root-P5 queue | Original951 source0a PG203RUNNING/default534held. NEXT206separatefastfence CLAIMEDbeforecode proposalfb9d; exactsamecadence/defaultscope/currentidentity+mergebase/stale_of/privacy, rawmetadata/fixed5provider checks. Controls+IR beforeadoption/actualPG; no wholeacceptance. P5App/testAppcustodyreleased/Core19cacheheld. |'
after = ('\n'.join(lines) + '\n').encode('utf-8')
(E / 'HF-before.md').write_bytes(before)
assert hp.read_bytes() == before and out('rev-parse', 'HEAD') == OLD
hp.write_bytes(after)
oid = git('hash-object', '-w', '--stdin', data=after).decode().strip()
out('update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out('diff-index', '--cached', '--name-only', OLD, '--') == 'docs/HANDOFF.md'
tree = out('write-tree')
head = git('commit-tree', tree, '-p', OLD,
           data=b'Claim separate next-selector pre-gate performance fork and release App custody\n').decode().strip()
out('update-ref', 'refs/heads/' + BR, head, OLD)
out('-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out('ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
result = {'at': stamp, 'status': 'NEXT206_PRIVATE_FAST_FENCE_CLAIM_COMMITTED_REMOTE_VERIFIED',
          'parent': OLD, 'head': head, 'tree': tree, 'claim_sha256': sha(raw),
          'only_HF_changed': True, 'original203951_untouched': True, 'main_origin_refs_unchanged': True,
          'App_testApp_custody_released_to_P5': True, 'phase5_phase6': 'OPEN'}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
