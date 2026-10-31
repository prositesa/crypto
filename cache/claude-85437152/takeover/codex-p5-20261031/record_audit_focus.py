from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=ROOT/'.claude/worktrees/project-status-remaining-dd262f';HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=ROOT/'.cache/p5-e17-audit1/P5-E17-AUDIT-AFFECTED13-result.json';r=json.loads(p.read_text(encoding='utf-8'));report=r['summary']['steps']['pytest-B']['report']
assert r['qualified'] and r['before']==r['after']==[] and r['image_before']==r['image_after']
assert report['outcomes']=={'passed':1502} and report['deselected']==0 and not report['failures'] and not report['skips']
assert r['head']=='445d116aba9958bb47908fb7e0024458a85eae21' and r['file_count']==2024
receipt=dict(format='p5.e17-audit-focus-result.v1',source=r['head'],files=2024,ZIP=r['archive_sha256'],result_sha256=sha(p),raw_sha256=r['log_sha256'],passed=1502,all_source_ZIP_image_collection_outcomes_held=True,old_Claude_2262='Preserved actualGREEN/headunknown/2026files, not exact-source inherited; fresh Gitfreeze2024 explicitly bound.',review='Parent independent of original Claude author reviewed audit-only scope: FULL writer transaction before effect, native actor token compatibility, fixedprefix boundSQL inStore, control-only replay afterverifiedwriterstartup, wrongcoreowner guarded+realpaper no-write control. No other source finding; no fullE17 acceptance.',authoritative_full_gate='NEXT/UNRUN',ARM='NEXT/UNRUN',phase_closed=False)
(HERE/'AUDIT-FOCUS-RESULT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **Phase5 CURRENT FULL CLOSURE'):
        lines[i]+=' Audit445d/2024/ZIPb3cb9ce7 FIRSTactualx86B1502PASS/raw72830f02, zerootheroutcomes/skips/deselect/errors/sourceZIP/imageheld. Candidateaudit-onlyreviewdirect(no finding) andstatics5GREEN; nativepreflightfirststoppedabsentP6-onlySourceTextselectorbeforeDocker, corrected13realmodules thenPASS. OriginalClaude2262/headunknown/2026 snapshot retainedasreported, notcurrentqualified. NEXT requiredfullx86Gate+actualrouteraudit/actor controls; no fullE17/5closure. StoreReads3fileCACHE READY9e292e36/statics/38DATAcases/nativeUNRUN; optionaluncomposedrisk/nonLIVEreturnUNAVAILABLE, realtrustedtimeoutmustbecomposed.'
    if line.startswith('| P5 E17 audit ports and service composition |'):
        lines[i]='| P5 E17 audit ports and service composition | ROOT01a187fc / win-naji; PR76 | Source445d/2024/ZIPb3cb9ce7 FIRST1502PASS/strictbrackets+collectionheld, statics5GREEN/directaudit-onlyreviewnofinding. Original2262/headunknown andpreflightstop preserved. NEXT fullauthoritativeGate andactualrouteraudit/actor controls, thenverifiedaudit-onlymerge; E17composition/portal/mutations/fullphaseOPEN. |'
    if line.startswith('| P5 E17 Store-backed admin reads |'):
        lines[i]='| P5 E17 Store-backed admin reads | ROOT01a187fc / win-naji; sourceauthor completedCACHEONLY | ImmutableREADY9e292e36: threeNEWStore/service/test files, staticsGREEN/19functions38DATAcases/8readonlypins; nativeUNRUN. GenuinecoreLIVE projection/fixedboundSQL/auditintegrity/explicittrustedtimeout/actualAuthorityState; risk/nonLIVE/uncomposedverbsUNAVAILABLE. NEXT parentreview/CAS/ownPRafterauditgoalqualification thennative; no factory/phaseclaim. |'
    if line.startswith('- 2026-10-30 (ROOT '):lines[i]+=' P5audit445d/2024 actual1502PASS(raw72830f02)/statics5GREEN, nextfullGate+ARM; original2262unknownheadnotborrowed. NewStoreReads3READY9e292e36/38DATA/nativeUNRUN.'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p5): record exact audit acceptance and preserve takeover evidence'],['git','push','origin','claude/p5-e17-compose']):subprocess.run(a,cwd=WORK,check=True)
print(json.dumps(receipt),flush=True)
