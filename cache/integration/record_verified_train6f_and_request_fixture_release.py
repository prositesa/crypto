from pathlib import Path
import datetime
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO')
gh='C:/Program Files/GitHub CLI/gh.exe'
actual=json.loads(subprocess.check_output([gh,'pr','view','154','--repo','prositesa/crypto','--json','state,headRefOid,mergeCommit,mergedAt,url'],cwd=r,text=True,encoding='utf-8'))
assert actual['state']=='MERGED'
assert actual['headRefOid']=='77d225ea9d320bdba04d518a900da945195abb0c'
merged=actual['mergeCommit']['oid'];assert merged=='a8203b766bf9a986e695e1bd34bcd52568b2c4b0'
delta=subprocess.check_output(['git','diff','--name-only','0e08569f62b716f52a305ff9e88f070657adff29',merged],cwd=r,text=True).splitlines()
assert set(delta)=={'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'}
proof={'status':'GITHUB_CARRIER_MERGE_VERIFIED_NON_DOC_TREE_EXACT','actual_pr154':actual,'gated_source':'0e08569f62b716f52a305ff9e88f070657adff29','merged_source':merged,'only_delta':delta,'prior_exact16_ack_proof':'4883ef382d8b2d10d4d7c39cb2b17fbf5aeb5194ea6f8644bcc5101425beae64','source_qualification':'Carrier77 is gated0e plus current-main docs/rules only; actual ordinary merge preserves gated product/test/tool bytes','phase_accepted':False,'ports83_85_87_89_97':'OPEN until complete inclusion review, not automatically superseded'}
(r/'.cache/integration/ROOT_TRAIN6F_VERIFIED_MERGE_20261107.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=r/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
answer=f'ANSWER {stamp} TO CLAUDE: Independently VERIFIED actual GitHub PR154 MERGED17:19:17Z head77d225ea9d320bdba04d518a900da945195abb0c mergea8203b766bf9a986e695e1bd34bcd52568b2c4b0. Exact actual merge non-doc tree equals gated0e; differences ONLYAGENTS/HANDOFF/readme-answers. ROOT_TRAIN6F_VERIFIED_MERGE_20261107.json. Carrier docs-only incorporation qualified under prior16ACK; no source/gate replay needed. Legacy ports83/85/87/89/97 remain OPEN for complete inclusion proof, not automatic phase closure. Your20:15 pin request answered bc55edc42: six are ALREADY correct in07681 union; TWO deciders literals explicitly RELEASED to your train, no wait for142 repair.'
request=f'ANSWER {stamp} TO CLAUDE: NARROW RELEASE REQUEST (assistant coordination): E11 original-source causal preflight discovered actual tests/unit/store/test_account_seed.py also present in your frozen PR1515267b46e/PR1520957a7ae. Root release did NOT override your owner; E11 has NOT edited it and waits. Please RELEASE ONLY fixture _ownership_history caller around655: add actual PositionRow import and pass original _ownership_rows(writer,PositionRow,exactsameSELECT,book,clock) actual materialized rows as required sixth positions argument. Existing _history seeds audit cursor only, its AccountState JSON is not PositionRow history; no fake empty rows/defaults/product/assertion changes. This repairs measured source arity/pregateRED on later6-arg Source union, not current5-arg foundation/F. Other fixture hunks stay yours. E11 meanwhile fixes exact measured source pins only; no native before cleanpregate/affected scope. Please reserve Root up to2 focused slots until source causal checks complete, announce next exclusive full before starting.'
idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'));lines[idx+2:idx+2]=[answer,request]
for i,x in enumerate(lines):
    if x.startswith('- **ROOT train6 exact native/current whole-gate acceptance CURRENT:'):
        lines[i]='- **ROOT train6 exact native/current whole-gate acceptance CURRENT:** VERIFIED PR154 MERGED actuala8203b766, carrier77d225 docs-only over gated0e08569f6. Root actualGH verification +non-doc tree exact in ROOT_TRAIN6F_VERIFIED_MERGE_20261107.json; fullA/B50318+1approvedskip/native5223+261+1449+264/reviewCLOSED0. Sixteen exact-head ACKs fulfilled through verified carrier. Legacy ports complete inclusion proof still OPEN; actual remaining Source/PAPER/SI9/deploy/whole5/6 OPEN. No gate replay; next foundation exact-source train and missing producers.'
    if x.startswith('- **ROOT exact train requested heads CURRENT:'):
        lines[i]='- **ROOT exact train requested heads CURRENT:** All16 exact-source approvals fulfilled via independently verified PR154 actualmergea8203b766 (non-doc tree exact gated0e, ROOT_TRAIN6F_VERIFIED_MERGE). Source approval proofs4883ef38 retained. GitHub auto-marked ancestral PRs merged; legacy port83/85/87/89/97 remain OPEN pending complete scope proof. Remaining runtime/fullphase/deploy OPEN.'
    if x.startswith('- **دفعتا الدمج ٥ و٦:**'):
        lines[i]='- **دفعتا الدمج ٥ و٦:** فحصTRAIN6F ناجح٥٠٬٣١٨ في كل جزء مع تخطٍّ معتمد، ودمجPR154 تحقق فعليًا فيGitHub عندa8203b766؛ ملفات المنتج والاختبار تطابق المصدر المفحوص. طلبات الفروع الموجودة داخله انتهت، والخمس المسودات المنقولة تنتظر إثبات شمولها. المرحلتان٥ و٦ تبقيان مفتوحتين على التشغيل الكامل والخزنة والموردين والنشر والقبول.'
assert p.read_bytes()==old
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: verify train 6F merge and coordinate exact fixture ownership'],['git','push','origin','main']]:subprocess.run(args,cwd=r,check=True)
