from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
q = root / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
proof = base / 'ROOT_U0_ALLOWLIST_FIX.json'
assert hashlib.sha256(proof.read_bytes()).hexdigest() == '4afcf247eebe86d8a256a21a108fd3361294c0b34391998e79a29e2be79b0d04'
p = json.loads(proof.read_bytes())
assert p['all14_RSC_raw_exact'] and p['functions_classes_AST_exact'] and p['stage1_only01_final_stage1_bound']
packet = q / 'typed-copy-contributor-v1/COPY_CONTRIBUTOR_FROZEN.json'
assert hashlib.sha256(packet.read_bytes()).hexdigest() == '6a9f07935ff464c448086bd817271e4e14b6577a3c38f83f35e4b235a378b3b4'
frozen = json.loads(packet.read_bytes())
assert frozen['head'] == '2bd6888f26ed793c4ba19aa9e287e8a5c55d453f'
selector = q / 'ROOT_COPY_CONTRIBUTOR_SELECTORS.json'
assert not selector.exists()
selector.write_text(json.dumps([frozen['selector']], indent=2)+'\n', encoding='utf-8')
hf = root / 'docs/HANDOFF.md'
raw = hf.read_bytes()
s = raw.decode('utf-8').replace('\r\n','\n')
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
entry = 'ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT: GovernedU0privacy successor4afcf247 SOURCECLOSED/ONLYDRAFT_HOLD root-kit-u0safe-1d1d08a8; newZIPf5b7ff5e/stage12096853f/finale7a3fe61. ReplacesTWO broadcontainerdetail prints with exactallowlistedgetters and removes knownunsupportedstatus example; currentmeasuredrunningtrue/stoppednil/healthblank explicitlynoSTOPPEDsuccess. All16functionsAST+14RSCrawexact/other20filesheld/source1d/image9d92/no335orbuildreplay/noU0userreplay. R1guard incorrectlyrejected retainedsafe no-detail si9bcensus; originalWF/generatedbytes preserved, guard now distinguishesdetailfromcensus; finishedexactexistingbytes withoutregeneration. Log1000<4096 HOLD/useramendmentstillPENDING/noeffectorACK/window. UIDtypedcopy contributor Source2bd6888f26ed793c4ba19aa9e287e8a5c55d453f/tree8b409535 CLEAN/PUSHED/packet6a9; ONEnewcaseUNRUN/18kind7caller64row/unknown-overlap-open-overflow-countmismatchUNKNOWN/ephemeralframesonlyscalarlabelsretained/inclusiveOVERHEAD_UNQUALIFIED. Wholeoldscenario/PAGE/4product+22controls helda80; static2GREEN, R1genericCodeflatlookupfailedBEFORErun andcorrectedrecursiveuniqueABIpreflight. RootactualdiffREADcloseddiagnosticSource; RootRELEASES currentDEFAULT3da9PG OWNnewdetachedrun-paper-copy2bd-pg/public2563+metadata2564/protectedUNQUALIFIED. AfterPGonlyONEnewnativecontributor diagnostic, no originala80/676/22replay/solecauseorperformancegrant.\n'
s = s.replace(anchor,anchor+'\n'+entry,1)
s = s.replace('governedstatepredicates/U0allowlistsuccessor beforeACK.', 'GovernedU0allowlistsuccessor4afcf247closedDRAFT; actualstatepredicate/U1stopped remainsbeforeACK.', 1)
lines = s.splitlines(keepends=True)
for prefix, value in {
    '| P6 SI9 authenticated initialization and recovery |': '| P6 SI9 authenticated initialization and recovery | Root01a187fc / actualuserU0 / win-naji | Original40+followup projection0478held. GovernedU0allowlist4afSOURCEclosedDRAFT/newZIPf5b7/stage120968/finale7a3; all14RSC/16functionsheld/no335replay. Runningtrue/stoppednil/healthblank, actualSTOPPEDfutureU1; log1000<4096HOLD/useramendmentPENDING. No ACK/transport/rolewindow; roles/lifecycle/wholegates/release/full6OPEN. |\n',
    '| P5 PRICE native target integration |': '| P5 PRICE native target integration | Rootqualification / UIDcontributorSource / win-naji | Actuala80cost1FAIL1teardownERROR/CLEAN6b1058/frontiere593; noexclusivecause/performancegrant. NewSource2bd/6a9 ONEtypedcopy18kind7caller64rowdiagnosticUNRUN/statics2GREEN/oldscenario+PAGE+product4+22held. RootcurrentdefaultPG ownrun-paper-copy2bd-pg thenONLYnewnativecase; no oldretry/readiness/PRIMARY/phasegrant. |\n'
}.items():
    hits=[i for i,l in enumerate(lines) if l.startswith(prefix)]
    assert len(hits)==1,prefix
    lines[hits[0]]=value
assert hf.read_bytes()==raw
hf.write_text(''.join(lines),encoding='utf-8',newline='\n')
agents=root/'AGENTS.md'
agents.write_text(agents.read_text(encoding='utf-8').rstrip()+'\n\n- A no-environment-output guard distinguishes broad container detail from an exact no-detail census. Preserve a correctly generated bundle when a validation guard itself fails; correct the narrow guard and verify the same immutable bytes rather than regenerate completed output.\n',encoding='utf-8',newline='\n')
for args in [['diff','--check'],['add','--','docs/HANDOFF.md','AGENTS.md'],['commit','-m','Bind safe router reads and qualify typed-copy contributor source'],['push','origin','main']]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
