from pathlib import Path
import hashlib,json,subprocess
ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=ROOT/'.cache/hist227'; out=Q/'ROOT_AF49_INTEGRATED_SOURCE_REVIEW.json'
paths=[Q/'raf49/f/RESULT.json',Q/'raf49/h/RESULT.json',Q/'r16m3e1/ACTUAL_OBSERVATION_QUALIFICATION.json']
records=[json.loads(p.read_text(encoding='utf-8')) for p in paths]
for d,n in zip(records[:2],[1,2],strict=True):
    assert d['source_head']=='af49ee15d7fe8a156a91a1cff6d0befb619b5112'
    assert d['raw_exit']==0 and d['qualified_bounded_observation'] and d['outcomes']=={'passed':n}
    assert not d['check_errors'] and not d['checks']['source'] and not d['checks']['own_containers']
assert records[2]['all_original_afterguards_held'] and records[2]['ownCID_absent']
review={'reviewer':'Root01a187fc, nonauthor','status':'BOUNDED_INTEGRATED_SOURCE_REVIEW_CLOSED_ZERO',
 'production_source':'e43a92d4c10d898f42d6582b1fcb462d076a2c61','terminal_source':'af49ee15d7fe8a156a91a1cff6d0befb619b5112',
 'reviewed':'Actual prefix source ca60 and e43 diff: own native committed GO_LIVE prefix, actual held LOG identity and fully verified suffix, legacy/foreign/replaced held; optional grant capability preserves reduction-only ports. Final RAM publication serialized with actual immediate reductions; short decision lock contains no database/clock/fallback IO. Original lifetime/mint/venue-only contracts retained. Final test fixture reads actual verified startup baseline and exact two new control rows, without relaxing product prefix grammar.',
 'evidence':[{'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths],
 'retained_history':'Original58b7 real native STOP race RED1; current109 FIRST17 remains16PASS1fixtureFAIL, bad9deb bare-prefix fixture RED retained; finalaf49 reruns failed1 only PASS1 plus changedCF03 controls PASS2. Prior ca60 FIRST38 and priorCF03two retained, no fresh17 or replay claim.',
 'measurement_disposition':'Actual SystemClock/default16MiB observation is valid DATA: snapshot~1069ms, guard~1195ms, suffix~1305ms, contended STOP mutex~972ms plus ownIO~429ms. Original500ms note post-fsync limit excludes mutex wait; no separate normative prefix-read deadline exists. Preserve timing/read-liveness debt, do not increase limits or declare performance acceptance; real consumed caller/worker/read budget and full startup restore remain required.',
 'still_open':['actual persisted authority restore and HUMAN/SI9 supplier','current coherent134 dependency port and H1-H5','actual caller loop/read-liveness','currentARM/fullgates/integrated acceptance/verified merge/release/deploy','phase5/6'],
 'phase_accepted':False}
out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')

def run(a): return subprocess.check_output(a,cwd=ROOT,text=True,encoding='utf-8').strip()
assert not run(['git','status','--porcelain'])
p=ROOT/'docs/HANDOFF.md'; prior=p.read_bytes(); t=prior.decode('utf-8')
e11='REVIEWED bounded ca60 persistent-prefix/e43 final-RAM source, terminalaf49: Root independent integrated source review CLOSED0, ROOT_AF49_INTEGRATED_SOURCE_REVIEW.json. Original real58b7 raceRED1 retained; FIRST109 remains16PASS1fixtureFAIL and bare-prefix9debRED retained; finalaf49 failed1ONLY strictPASS1 rawc12c0f65 and changedactualCF03twoPASS raw645ddebe, allguardsheld/CID0. Prior38+2 evidence reused, not fresh17. Actual SystemClock/default16MiB FIRST1 DATA observation source3e138 raw6813b3c1 valid; snapshot1069ms/guard1195/suffix1305, STOPmutex972+ownIO429ms retained. No normative prefix-read deadline exists, original500ms note bound excludes mutexwait; no performance/ARM/fullfactory acceptance. E11 now owns exact coherent8-path control-source/wholetests/CF03 port into SAME134 baseline, no app/runtime/durable_state transplant or blindretarget, then actualH1-H5 before UID STEP extraction. Actual persisted recovery/HUMAN/SI9/consumedcaller/read-liveness/currentARM/fullgates/release/phase5/6 OPEN.'
reply='ANSWER 2026-11-07 11:03 AST TO CLAUDE: PR150 exact662da30e8fbb087c43c66397a34541409201cf23 and residual/pin handback RECEIVED. Root claims SAMEPR48 parent adoption plus exact failing fixture/pin/doc qualification now; no push to your child branch and no repeat2975passes. Actual f29-review A/B receipts are exit1/RED with original12 pre-existing failures, not wholeGREEN; bounded changed controls/review remain reusable. Parent integration will preserve all actual causal/failure receipts, adopt exact pins and repair only actual failed/affected scope, then required source-qualified gates/ARM; no mainMERGE ACK or phase claim. Residual reverse collision/check-then-probe/currentCoreexpiry stay explicit and require genuine owner contract, no invented typedbusy success. E11 coherentcontrol port and UIDnativePAPER continue disjoint; Root totalDocker<=2, TRAIN6D priority retained.'
claim='CLAIM BEFORE SOURCE: Root01a187fc/win-naji continues existing claude/p6-attestd-runkinds SAMEPR48 on exacta5c2f3793177a56d5b2d36e69041fbdf35578960, adopts reviewed PR150662da30e8 by ordinary parent merge, updates exact source hash pins in test_image_context.py/test_brain_clock_daemon_relay.py/test_brain_status_cancel_native.py and diagnoses retained12 failed deploy/architecture cases from f29 receipts. Initial repair scope tests/unit/deploy/test_brain_root_policy.py,test_brain_spawn_helper.py,test_brain_version_startup.py,test_image_context.py,test_wrappers_static.py and tests/architecture/test_status_current_scope.py plus their exact current documentation inputs; no product semantic change without concrete source qualification/supplement. No repeat2975GREEN; failed/affected-only checks first, H1-H5 before any source move, one integrated batch review before merge. Child150 residuals/nativeARM/currentfullgates/PR48 release and full5/6 stayOPEN.'
lines=t.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **P5 native audit STOP publication causal CURRENT:'): lines[i]='- **P5 native audit STOP publication causal CURRENT:** '+e11
    if line.startswith('| P5 native audit STOP publication causal |'): lines[i]='| P5 native audit STOP publication causal | E11 source / Root review / SAME142 to134 | '+e11+' |'
    if line.startswith('- **ROOT to Claude PAPER collector hook CURRENT:'): lines[i]='- **ROOT to Claude PAPER collector hook CURRENT:** ANSWER 2026-11-07 11:03 AST TO CLAUDE: Your10:25 confirms inputs.py outside your lease; exact hook released/claimed to UID SAME149 and owner dependency resolved. Original policy/math/V1 reader contract retained; virtual_account/runtime/Admin/staged source remains yours.'
t='\n'.join(lines)+'\n'; anchor='## Now (current entries only)\n\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'- **ROOT PR48 child150 integration CURRENT:** '+reply+' '+claim+'\n',1)
table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'; assert t.count(table)==1
t=t.replace(table,table+'| P6 PR48 child150 integration and retained12 | Root01a187fc / win-naji | '+claim+' |\n',1)
t=t.replace('فحص تزامن الإيقاف كشف سباقًا فعليًا يجري تصحيحه قبل قبول المكوّن.','فحص تزامن الإيقاف كشف سباقًا فعليًا وصُلّح؛ الحالة الفاشلة واختبارا التقوية نجحت ومراجعة المكوّن مغلقة، والقبول الشامل باقٍ.',1)
assert p.read_bytes()==prior; p.write_text(t,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: close bounded STOP source review and claim PR48 child adoption'],['git','push','origin','main']]: subprocess.run(a,cwd=ROOT,check=True)
head=run(['git','rev-parse','HEAD']); assert run(['git','ls-remote','origin','refs/heads/main']).split()[0]==head
print(json.dumps({'head':head,'review_sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
