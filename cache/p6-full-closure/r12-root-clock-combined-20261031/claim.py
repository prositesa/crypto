from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
HERE = Path(__file__).resolve().parent

def out(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()

assert out('rev-parse', 'HEAD') == '305cf9be0384d3d770a24ca2567bb9601d3c093c'
assert not out('status', '--porcelain')
previous = json.loads((HERE.parent / 'pr48-pr70-runtime-integration-20261031/CLAIM.json').read_text(encoding='utf-8'))
claim = dict(
    format='p6.existing-clock-engine-combined-source-rebind.v1',
    owner='ROOT01a187fc/win-naji', source_before_claim=out('rev-parse', 'HEAD'),
    effective_scope='SAME R12/full6 contract511/Brain854c/Linux3991/SIfef0/FV6240 amendments6/SI6A/QSI3-1A3. No capability expansion.',
    reason='Actual Root STATUS three production inputs and strict helper-client86ad now combined; old bounded CLOCK849d used older inputs and cannot be inherited.',
    reuse='IR24 positive strict V5 engine, exact runner/driver function AST, source-only metadata rebinding. Gates12 API/constants, native-control function AST, typed judges and resource inspector must hold. No test/default/resource/privilege/assertion changes.',
    changed_input_policy='Qualify exact currentcriticalpins and staged Root3; retain actual previous failures/results. Positive only first; do not replay negative without concrete affected concern.',
    limits='default Docker capabilities/networknone/4g, sourceRO/private scratchRW/frozenmanifestRO, own CID only, same before-after sourceZIP/image/FD/process/staging cleanup and strict terminal judging.',
    target='Fresh committed-source ZIP and fresh positive-only bound directory under canonical cache; cache-only scripts/evidence plus own HANDOFF lines.',
    parallel='SBox code author cache-only; four bases remain unchanged and must hold before source adoption. No author files edited by parent.',
    root_source=previous['retained_Root_source_hashes'],
    helper_client=previous['incoming4SBox_match_author_base']['src/trader_safebox/attestd/helper_client.py'],
    phase_ready=False, native_executed=False,
)
path = HERE / 'CLAIM.json'
assert not path.exists()
path.write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
pin = hashlib.sha256(path.read_bytes()).hexdigest()
handoff = WORK / 'docs/HANDOFF.md'
before = handoff.read_bytes()
lines = before.decode('utf-8').splitlines()
updates = {
    '- **P6 integrated startup CURRENT CLAIM': '- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji; 2026-10-31):** Phase6 OPEN then7then8. PR48 ordinarymerge305cf9be0 actuallycommitted/pushed, combinesRootSTATUS3/new58/pin4 andCoreR12/currentSTATUSintent/cancelphysicaldebt/client86ad/EOF/main73; all18changedPython staticsGREEN andeveryfunction exactoneparent. Alloriginal2488/62/imageONE/1678+repairedONE stayonoriginalsources. NEW boundedCLOCK combined-source claim' + pin + ' BEFOREwork: reuseexistingstrictV5 positive-only engine/judges/resources afterexactfunction-AST/Gate12/constants/provenanceproof; currentRoot3+client86ad requireactualinteractioncheck. No oldnativeverdict inherited. SBoxcodeauthorRUNNING cacheonly underfafb, keepfourbasesheld; actualinstalledidentity missing/defaultHELD andRunner/factory glueremain. P0 crossRouterOSUIDmaps/SO_PEERCRED unrun; user-onlyRouterOS/currenttest-onlykit/nativejudging andPIDvisibility required. Full6stillrequiresaccountlifecycle/CLIinstallation+HELLOidentity/portal/currentwheel/signedimages/CoreUID/RO/ARM/wholegates/mutations/SIZE/manualclassifier/SI925/sameintegratedreview/verifiedmerges/release/deploy/routeracceptance/SI9. Effectivecontract511/Brain854c/Linux3991/SIfef0/FV6240/AMENDMENT6/SI6A/QSI3-1A3 unchanged. NoClaude5 takeover/7/8/LIVE/paid/secrets/RouterOSacts. Evidence .cache/p6-full-closure/r12-root-clock-combined-20261031/ andoriginalcomponentreceipts.',
    '| P6 CLOCK ephemeral observer lifetime |': '| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / win-naji; PR48 DRAFT | ACTIVE combinedRootSTATUS3+client86ad interaction underclaim' + pin[:16] + '. Old849d boundedengine and4823 safety stayonbffb/client16bd; neither impliesnewsourcepass, actualliveRootgap/fullfactory/ARM/P0. NEXT sourcefreeze/metadata-onlystrictV5positiveASTproof thenactualonecontrol. No source/kernel/resource/controlchanges. |',
    '- 2026-10-30 (ROOT ': '- 2026-10-30 (ROOT current2026-10-31): Phase6 OPEN. ActualPR48runtimeintegration305cf9be0 complete/pushed; RootSTATUSsource62PASS andimagepinONE, R12original1678PASS+failedONErepairedPASS retainedontheiractualsources. NewcombinedCLOCKpositive claimedbeforemetadata-onlyrebind; actualnativeUNRUN. SBoxauthorRUNNING/cacheonly, measuredidentity/factory/Runner/portal/accounts/P0/ARM/wholegates/release/deploy/SI9remain. No7/8 expansion.',
}
for prefix, value in updates.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
assert handoff.read_bytes() == before
handoff.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['git','add','docs/HANDOFF.md'], ['git','commit','-m','docs(p6): claim combined Root CLOCK qualification'], ['git','push','origin','claude/p6-attestd-runkinds']):
    subprocess.run(args, cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin, 'claim_commit': out('rev-parse','HEAD')}), flush=True)
