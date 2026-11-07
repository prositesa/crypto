import hashlib,json
from pathlib import Path
C=Path(__file__).parent;P=C/'SOURCE_FIRST2_OUTER_RESULT.json';r=json.loads(P.read_text(encoding='utf-8'))
assert r['qualified'] and r['host_identity_held'] and not r['owned_label_cids']
assert r['inner']['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':2}
q={'status':'QUALIFIED_SOURCE_REFUSAL_ONLY','source':r['source'],'archive_sha256':r['inner']['archive_sha256'],'raw_sha256':r['inner']['log_sha256'],'outer_path':str(P),'outer_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'passed':2,'all_guards_held':True,'owned_cid_absent':True,'limits':['Actual Source refuses audit-valid declared financial absence without owned checkpoint','Original native own-Store read/foreign Clock control passes','No complete Source adoption, positive financial publication or phase acceptance']}
(C/'SOURCE_TERMINAL_QUALIFICATION.json').write_text(json.dumps(q,indent=2)+'\n',encoding='utf-8')
h=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime/docs/HANDOFF.md');s=h.read_text(encoding='utf-8');a=s.index('P6 is RUNNING, NOT READY. Native Source now distinguishes');b=s.index('\n\n',a)
old=s[a:b];prior=old[old.index('P6 append-only absence FIRST23'):]
s=s[:a]+'P6 Source provenance FIRST2 is strict native x86 PASS2 on2490379fe, raw1cf08aec3e8e77e53c905b0c2341792fd655bcebecd6c07e893cea5d2622ffb9. Full2476/ZIPef8cc7c1; all host HEAD/index/physical/helper/frozen/archive/image guards held, no skips/deselections/failures and owned CID is absent. Actual Source refuses audit-valid declared absence without owned checkpoint; original own-Store read and foreign Clock refusal remain valid. Derived financial rows do not become exchange VenuePosition zero and their keys stay tracked. This is refusal/provenance qualification only, not complete Source/financial adoption or phase acceptance. Full publisher work continues. Evidence: native-position-absence-preflight-v1/SOURCE_TERMINAL_QUALIFICATION.json. '+prior+s[b:]
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('| E13/E17 native reconciliation runtime |'):
  lines[i]='| E13/E17 native reconciliation runtime | P6 / p6_parent_failure_cleanup / win-naji | RUNNING, NOT READY. Absence mechanics23 and Source provenance2 strict PASS on their exact sources; all guards/CID0. Actual complete-pass financial publisher/Guard/position/fill/protection obligations and integrated acceptance remain open. |'
 elif line.startswith('- P6 absence mechanics23'):
  lines[i]='- P6 absence mechanics23 and Source refusal/provenance2 qualified with all guards/CID0. No complete native financial adoption or phase acceptance; continue actual publisher.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(q))
