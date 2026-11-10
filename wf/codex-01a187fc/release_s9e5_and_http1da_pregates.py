from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
q=root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
e=root/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/current-bridge-source-v1/review-remedy-v1'
for p,sha in [(e/'OPERATING_BRIDGE_REMEDY_SOURCE_PACKET.json','14a87d65dc0f3ce77c7197922e5653abca036df03b9a1ff3baadca11c7e0eac8'),(q/'http-cleanup-caller-cancel-v1/FROZEN.json','07fd92df07b376deea3e181b6d130db105c1e3932fc2625d5954bcbcc1cb6438')]:
    assert hashlib.sha256(p.read_bytes()).hexdigest()==sha
selector=q/'ROOT_HTTP_CANCEL_OBSERVED1_SELECTORS.json'
assert not selector.exists()
selector.write_text(json.dumps(['tests/contract/transport/test_lifecycle.py::test_httpx2_cancel_handoff_records_real_peer_terminal_before_cleanup'],indent=2)+'\n',encoding='utf-8')
hf=root/'docs/HANDOFF.md'
raw=hf.read_bytes()
s=raw.decode('utf-8').replace('\r\n','\n')
anchor='## Now (current entries only)\n'
assert s.count(anchor)==1
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO ROOT/RECON: CurrentS9twofindingrepair e5d30f2e4d85dae32899383c7943966c56c3c176/treef6b4967e CLEAN/PUSHED/14a87d65/FROZENaef78;4products+wholetest+3docs delta, otherStore/Runtime/recovery/Recon exact5e,540old/13literal/old31 held+7cold38ALLUNRUN. RAMgenericphysicalcheckremovedONLY2lines/explicitphysicalatSAMEWriterunit+old_runoperatingheld. ExactearlierRiskparentEOF219prefix/originalnativeToken/prepared43476held; inertorigin+onceissuedwitness authenticateBOTHcheck/require beforecall, earlyforeigndup/coldalias+Codecontrols. Static8GREEN; priorcadfbOPEN2 retaineduntilSAMEReconclosure. RootRELEASES DEFAULTPG OWNrun-s9-remedy-e5-pg/public2565+metadata2566/protectedUNQUALIFIED; no38nativeuntilqualification+review. HTTPnewfailure-specific Source1da2f0f73b8049d90664081e0c9d2e3d2bee1af1/tree800c9077 CLEAN/PUSHED/07fd92df/static1GREEN, old3/alloldfunctions/wholeproduct676held. Newrealpeer terminal EOF/TIMEOUT/RESET/FD/thread+actualtransportFD/closing/times BEFOREownedfinally, separatelylabelledcleanup notEOFgrant; original30s/scenario/oracles held, NEW1UNRUN. RootactualWHOLEdiffREAD SourcecloseddiagnosticONLY; release DEFAULTPG OWNrun-http-cancel1da-pg/public2563+metadata2564/protectedUNQUALIFIED thenONLYnewnativecase/noold2passreplay. Two independentdefaultToolqualifications/ownfrozenWs, no productimports/nativebyagents. NoStage1RootACK/transport/rolewindow; actuallog359894be closedonlyfloor/rules, actualrolesFULL5/6OPEN.\n'
s=s.replace(anchor,anchor+'\n'+entry,1)
lines=s.splitlines(keepends=True)
for prefix,value in {
    '| P5 nonempty S9 operating recovery facts |':'| P5 nonempty S9 operating recovery facts | Rootqualification / Reconsamebatch / win-naji | RepairedSourcee5d30f2e4/14a87d65/static8GREEN/38ALLUNRUN/old540+31held. EarlierRiskparentorigin+explicitSAMEWriterphysicalguard; priorcadfbOPEN2 retained/SAMEreviewclosureRUNNING. RootcurrentdefaultPG ownrun-s9-remedy-e5-pg/public2565+metadata2566/protectedUNQUALIFIED. Actualeffectsclosedpositive/cancel/default/midnight/fullS9HOLD. |\n',
    '| P5 native HTTP cancellation cleanup |':'| P5 native HTTP cancellation cleanup | Rootqualification / Reconstaticsource / win-naji | Originald10local3PASS/native1FAIL2PASS92592a5e preserved. NewSource1da/07fd92df/static1GREEN NEW1UNRUN/old3+product676held; realpeerterminal+FD/thread/times beforeownedcleanup. RootcurrentdefaultPG ownrun-http-cancel1da-pg thenONLYnewnativecase. CauseUNKNOWN/no vendor/productfix/phasegrant. |\n'
}.items():
    hits=[i for i,l in enumerate(lines) if l.startswith(prefix)]
    assert len(hits)==1,prefix
    lines[hits[0]]=value
assert hf.read_bytes()==raw
hf.write_text(''.join(lines),encoding='utf-8',newline='\n')
for args in [['diff','--check'],['add','--','docs/HANDOFF.md'],['commit','-m','Qualify repaired recovery origin and measured HTTP peer control'],['push','origin','main']]:
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=root,env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
