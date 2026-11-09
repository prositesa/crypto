from pathlib import Path
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer');Q=Path(__file__).parent
proof=json.loads((Q/'LINE_COALESCING_SOURCE_PROOF.json').read_text(encoding='utf-8'));test='tests/unit/service/test_native_paper_initial_state.py'
assert hashlib.sha256((W/test).read_bytes()).hexdigest()==proof['test_sha256']
p=W/'docs/HANDOFF.md';b=p.read_bytes();lines=b.decode('utf-8').splitlines()
changes=[
('- E11: التشخيص الفعلي الأخير بقي غير حاسم', '- E11: تصحيح المراقب صار محفوظًا وفحوصه الساكنة ناجحة: تكرار أحداث السطر لا يُسقط قياس الجذر الأصلي، وتبقى الأجزاء غير المثبتة «غير معروفة». المنتج والحماية والمال والمهل والاختبار الأصلي بلا تغيير. فحص التحضير والمراجعة ثم إعادة الاختبار الفاشل الواحد باقية؛ السبب والإغلاق الكامل لا يزالان مفتوحين.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 ACTUAL_FE4_RED_UNKNOWN observerLINE_FIX CLAIM', 'E11 / e11_takeover / win-naji CURRENT SAME149 LINE_COALESCED_DIAGNOSTIC SOURCE_FROZEN/nativeONE_UNRUN. ActualFE4RED1/CLEAN72.38s/UNKNOWN6bc51751 preserved/noRootorTiminginference. HOSTexactoriginalguard4387876f measuredhealthy11LINEvisits root1292revisit oldcap10falseoverflow; fixedONLYalreadynewobserverclass/helper: percalluniqueclauselines/repeatcountseparate256saturation, callcap64/eventcap256 unchangedseparateflags. Exactfailedframe/directRootRETURN/lifetimefacts emitteddespiteunclassifiedclause(pathUNKNOWN); noExtraRootreads/Root-frame-object retention orsuppliedgetter, sameerrorbare-raise/fixed2localCodemasks/toolretire exactFE4. Staleframeidrecordremovedoncallcap. HOSTactualnewobserverAST95642629 2DATAmechanismcontrols showhealthyrepeatnooverflow andnonprefixpathUNKNOWNstillflags/errorpreserved; notnativepredicateproof. Wholemoduleinverse EXACTONLY2observernodes, ALLACTIVEoracles/old7/defaultfixture/schedule/READ1000TOTAL6000/4s/30s/imports/productsBYTEEXACTFE4/107. Proof8bbecdb5/test071a4b77; Ruff/format/mypy1GREEN; existingAGENTlesson60 extension3lines samefix/no newnumber. Claim47eeb beforecode, oldresult/proofs/reviews/PG retained. CurrentdefaultPG NEXT/frozenRootsame-deltareview/failedONEonly; no Runtime/native_paper/UID/RoototherW/genuineentryc6 edits, no productcausefix/ACTIVE500/default/ENTRY/phaseupgrade.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 actualFE4UNKNOWN observerLINEfixCLAIM |','| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 correctedLINEdiagnosticSOURCE_FROZEN | ActualFE4UNKNOWN preserved; ONLY2observernodes changed, oldwholemodule/oracles/products/defaults exact. Coalesceduniqueline/separate64call-256eventcaps, exactoriginalflagsretainedpathUNKNOWN; HOST2metadataqualifiedonly. Proof8bbec/test071a/Ruff-format-mypy1GREEN/lesson60extended. NextPG/samedeltaRootreview/failedONE, noRootcause/guard/budget/phaseclaim. |'),
]
for prefix,replacement in changes:
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(ids)==1,(prefix,ids)
    lines[ids[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n';p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add',test,'docs/HANDOFF.md','AGENTS.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','test: coalesce repeated guard lines without losing original failure evidence'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
d={'head':head,'test_sha256':proof['test_sha256'],'source_proof_sha256':hashlib.sha256((Q/'LINE_COALESCING_SOURCE_PROOF.json').read_bytes()).hexdigest(),'selector':proof['selector'],'source':'ALLproducts/alloldoracles/defaults/scheduleBYTE/ASTEXACTFE4/107','checks':'ruff/format/mypy1GREEN/HOST2observermetadata-only','native':'UNRUN/RootonlyfailedONE/newcurrentPG/samedeltareview; predicateUNKNOWNuntilactualfacts','currentPG':'NEXT','AGENTS':'ONLYexistinglesson60+3lines'}
p=Q/'COALESCED_FROZEN.json';p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'frozen_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'test_sha256':proof['test_sha256']}))
