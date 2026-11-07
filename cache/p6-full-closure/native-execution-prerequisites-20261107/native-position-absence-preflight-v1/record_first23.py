import hashlib,json
from pathlib import Path
C=Path(__file__).parent
P=C/'FIRST23_OUTER_RESULT.json';r=json.loads(P.read_text(encoding='utf-8'))
assert r['qualified'] and r['host_identity_held'] and not r['owned_label_cids']
assert r['inner']['summary']['steps']['pytest-A']['report']['outcomes']=={'passed':23}
q={'status':'QUALIFIED_FOCUSED_MECHANICS_ONLY','source':r['source'],'full_git_files':2476,'archive_sha256':r['inner']['archive_sha256'],'raw_sha256':r['inner']['log_sha256'],'outer_path':str(P),'outer_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'passed':23,'new':13,'affected_original':10,'host_before_after_held':True,'archive_image_held':True,'owned_cid_absent':True,'limitations':['Declared DATA FULL row mechanics and existing native history/reader checks only','No complete Source pass/financial/adoption or phase acceptance','No ledger/cash/reservation release; schema/base/authorizer/Portfolio/trade_wiring unchanged']}
(C/'TERMINAL_QUALIFICATION.json').write_text(json.dumps(q,indent=2)+'\n',encoding='utf-8')
h=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime/docs/HANDOFF.md');s=h.read_text(encoding='utf-8');a=s.index('P6 is RUNNING, NOT READY. Append-only absence codec/history');b=s.index('\n\n',a)
s=s[:a]+'P6 append-only absence FIRST23 is strict native x86 PASS23 on 2e92f048b, rawf7805694420a6ea6ec208c42c45737e27672852e95226ce0100a0b8b86a56f1a. Full2476/ZIP9b62b570; all host HEAD/index/physical/helper, frozen/archive/image guards held, no skips/deselections/failures and owned CID is absent. New DATA/mechanics13 and genuinely affected original position-history/real-reader10 pass. Actual SQL proof/effect pairing and rollback work; missing/duplicate markers refuse. Original terminal-filled reservations remain conservative while real closed-trade/flat reader behavior stays valid. This qualifies only row/history mechanics, not the native Source complete-pass/current financial/account/Guard authorization or full publisher. Schema, trigger, base, authorizer, Portfolio and trade_wiring remain exact. Source is still NOT READY for phase acceptance. Next: connect complete owned FULL publication and explicit derived-provenance handling without fabricating VenuePosition or releasing capacity. Evidence: native-position-absence-preflight-v1/TERMINAL_QUALIFICATION.json.'+s[b:]
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('| E13/E17 native reconciliation runtime |'):
  lines[i]='| E13/E17 native reconciliation runtime | P6 / p6_parent_failure_cleanup / win-naji | RUNNING, NOT READY. Absence FIRST23 strict PASS on2e92; all source/archive/image/cleanup held. New13+affected10 mechanics/reader scope only; no Source financial adoption or phase acceptance. Full publisher and integrated gates/review remain open. |'
 elif line.startswith('- P6 authored append-only absence FULL row mechanics'):
  lines[i]='- P6 absence FIRST23 strict PASS on2e92 with all guards/CID0; new13 and affected reader/history10 bounded. No Source adoption/capacity release or phase acceptance. Continue complete native publisher.'
h.write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(q))
