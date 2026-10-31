from pathlib import Path
import hashlib
import json
import re
import subprocess
import tomllib

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
HERE=Path(__file__).resolve().parent
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def out(*args): return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').strip()
assert sha(HERE/'READY.json')=='4d4405000b607b32c0991e70dfc30f2f7bc51a88058c2406ac4acd552b4be594'
ready=load(HERE/'READY.json');claim=load(HERE/'CLAIM.json')
assert ready['claim_sha256']==sha(HERE/'CLAIM.json')
assert ready['before_for_parent_CAS']==claim['before_sha256']
assert out('rev-parse','HEAD')=='fa2d3ce1bb11456dbc8a4993ffb509d8d10df34b'
assert not out('status','--porcelain')
for name,pin in ready['evidence_hashes'].items(): assert sha(HERE/name)==pin,name
for name,pin in ready['source_pins'].items(): assert sha(HERE/'files'/name)==pin,name
for name,pin in ready['before_for_parent_CAS'].items(): assert sha(WORK/name)==pin,name
new=set(ready['source_pins'])-set(ready['before_for_parent_CAS'])
assert new==set(claim['new_only']) and all(not (WORK/name).exists() for name in new)
readonly=load(HERE/'readonly-input-pins.json')['pins']
for name,pin in readonly.items(): assert sha(WORK/name)==pin,name
static=load(HERE/'static-final2.json')
assert static['all_green'] is True and all(c['exit']==0 for c in static['commands'])
assert sha(WORK/'pyproject.toml')==ready['config_sha256']==static['config_sha256']
manifest_path=WORK/'src/trader_safebox/data/MANIFEST.toml'
manifest_before=manifest_path.read_bytes();before=tomllib.loads(manifest_before.decode('utf-8'))
rows={r['path']:r for r in before['file']};assert len(rows)==len(before['file'])==271
for name,pin in ready['before_for_parent_CAS'].items():
    assert rows[name]=={'path':name,'kind':'FILE','sha256':pin}
assert not new.intersection(rows)
intent=dict(format='p6.sbox-status-parent-source-adoption.v1',owner='ROOT01a187fc/win-naji',head_before=out('rev-parse','HEAD'),claim_sha256=ready['claim_sha256'],ready_sha256=sha(HERE/'READY.json'),CAS_before=ready['before_for_parent_CAS'],after=ready['source_pins'],readonly_inputs_held=readonly,static_evidence_reused_only_on_exact_source_config_inputs=True,manifest_policy='Only four FILE hashes refresh plus four new FILE inventory rows; all old kind/bind/lock metadata exact, no waiver.',native_executed=False,phase_ready=False)
assert not (HERE/'parent-adoption.json').exists()
(HERE/'parent-adoption.json').write_text(json.dumps(intent,indent=2)+'\n',encoding='utf-8')
(HERE/'manifest-before.toml').write_bytes(manifest_before)
text=manifest_before.decode('utf-8')
for name,pin in ready['before_for_parent_CAS'].items():
    pattern=r'(\[\[file\]\]\s+path = "'+re.escape(name)+r'"\s+kind = "FILE"\s+sha256 = ")'+pin+r'(")'
    text,count=re.subn(pattern,lambda m:m[1]+ready['source_pins'][name]+m[2],text)
    assert count==1,name
new_rows=''.join('\n[[file]]\npath = '+json.dumps(name)+'\nkind = "FILE"\nsha256 = '+json.dumps(ready['source_pins'][name])+'\n' for name in sorted(new))+'\n'
where=text.index('[[lock]]');text=text[:where]+new_rows+text[where:]
after=tomllib.loads(text);after_rows={r['path']:r for r in after['file']}
assert len(after_rows)==len(after['file'])==275 and set(after_rows)==set(rows)|new
assert after['lock']==before['lock'] and after['format']==before['format']
for name,row in rows.items():
    want=dict(row)
    if name in ready['source_pins']: want['sha256']=ready['source_pins'][name]
    assert after_rows[name]==want,name
for name in new: assert after_rows[name]=={'path':name,'kind':'FILE','sha256':ready['source_pins'][name]}
for name in ready['source_pins']:
    target=WORK/name;target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes((HERE/'files'/name).read_bytes())
assert manifest_path.read_bytes()==manifest_before
manifest_path.write_text(text,encoding='utf-8',newline='\n')
for name,pin in ready['source_pins'].items(): assert sha(WORK/name)==pin,name
intent.update(manifest_before_sha256=hashlib.sha256(manifest_before).hexdigest(),manifest_after_sha256=sha(manifest_path),manifest275_kind_bind_locks_exact=True,source8_after_CAS_exact=True)
(HERE/'parent-adoption.json').write_text(json.dumps(intent,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';original=p.read_bytes();lines=original.decode('utf-8').splitlines()
updates={
    '- **P6 R12 SBox STATUS source CURRENT':'- **P6 R12 SBox STATUS source CURRENT (ROOT01a187fc / win-naji; author /root/p6_helper_runtime completed):** ADOPTEDsource8 viaactualbase4CAS onPR48 afterimmutableREADY4d440500/API09088629/ASTb2a356f8/oldbehavior722c28f8/config6352/readonly16pins allheld. Existingaccounts690170/helpercliente fc605(withoutspace:efc605c3)/protocol20999/serverfc589; newstatus_protocol7fee/status_executioned88/testoperation7f49/testprotocol00e3. Exact6publicrequest/14protectedcontext/model-free12helper/profileUID/sharedslots/ownedpipes/sealedreadonlyoutput16/knownnochildrefusal; realRootterminal+EOF+ownedpipes mandatory, JSONCOMPLETE/failure/untypedEOF notproof. NativeidentityfreshCLOCKbeforecredentialhelper/cachedafterauth; cancellationafterpermitretirementonlydenyoutputfromgenuineRootexit+cleanup, racyEXITED0keepsrawRootbutCANCELLEDoutputstop; unknowncleanup retainsdebt. MissinggenuineStatusIdentityPort.current/revalidate installedcode+currentCoreHELLO producer andRuntimeInputs/factory/Runner glue=>defaultHELD BEFOREhelper, no desiredpin-as-measurement. Sixoldfunctions additiveonly, other140defs/all86adhelperauth/EOF/CLOCK body/defaults exact; oldCALL/R7 decisions normalizeexact. ScopedRuff8/format8/lockedstrictmypy8 GREEN reusedonlyonexactsource/config/readonlyinputs. New20functions/70literalDATA+realFD/pipe/seal/cancelcases ASTvalidated/noreservedrequest; FIRSTnativeUNRUN. Manifest275 ONLYfourFILEhashrefresh+fournewFILErows, alloldkind-bind-locks exact. SAMEintegratedrevieweractuallyRUNNING IR26, no per-sliceapprovalblock orphaseclaim. NEXT freeze/currentnew70+actuallyaffectedarchitecture/callers controls, resolveactualRED underowner, thenmeasuredidentity/factory/Runner/Root/ARM/P0/IMAGE/wheel/SIZE/manualclassifier/gates/review/merge/release/deploy. Evidence .cache/p6-full-closure/r12-sbox-status-source-20261031/{READY,parent-adoption,static-final2,selectors}.json. Whole6OPEN; no7/8/LIVE/paid/secrets/RouterOS.',
    '- 2026-10-30 (ROOT ':'- 2026-10-30 (ROOT current2026-10-31): Phase6OPEN. CombinedRootCLOCKpositiveactualPASS3873/2173/result4d068b19. NewSBoxSTATUSsource8 adoptedafterimmutable4d4405/base4CAS/readonly16/statics8; manifest275preservesallkind-bind-locks. FIRST70+actuallyaffectednativeUNRUN; SAMEintegratedreviewerRUNNING IR26. Missingactualinstalledidentity+CoreHELLO/factory/Runner keepsSTATUSHELD; portal/accounts/P0/ARM/wholegates/wheel/images/review/release/deploy/SI9remain. SI5+SI7codeactualGitHubMERGED/imported; finaloperationalcomposition/SI9notclosed. No7/8 expansion.',
}
row_at=[i for i,x in enumerate(lines) if x.startswith('| P6 R12 SBox')];assert len(row_at)==1
lines[row_at[0]]='| P6 R12 SBox STATUS binding/execution/output | ROOT01a187fc / win-naji; author completed/cache frozenREADY4d440500, parentadopted | Source8+manifest275 delivered/statics8GREEN/base4CAS+readonly16held. FIRST20functions/70casesnativeUNRUN, SAMEintegratedIR26RUNNING. No fabricatedmeasurement/Root/factory/ARM/P0pass; defaultHELDmissingactualidentity+HELLOproducer. NEXT newactualnative/affectedchecks thenfactory/Runner/target/wholeclosure. |'
for prefix,value in updates.items():
    at=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(at)==1,prefix
    lines[at[0]]=value.replace('helpercliente fc605(withoutspace:efc605c3)','helperclientefc605c3')
at=next(i for i,x in enumerate(lines) if x.startswith('- **P6 integrated startup CURRENT CLAIM'))
lines[at]=lines[at].replace('SBoxcodeauthorRUNNING cacheonly underfafb, keepfourbasesheld; actualinstalledidentity missing/defaultHELD andRunner/factory glueremain.','SBoxsource8ADOPTED underfafb/READY4d440500 afterbase4CAS/readonly16/static8held; manifest275 exactoldkind-bind-lock+4newFILEs. FIRST70nativeUNRUN, SAMEintegratedIR26reviewerRUNNING. Actualinstalledidentity+currentCoreHELLO producer missing/defaultHELD andRunner/factory glueOPEN.')
assert p.read_bytes()==original;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
staged=[*ready['source_pins'],'src/trader_safebox/data/MANIFEST.toml','docs/HANDOFF.md']
subprocess.run(['git','add',*staged],cwd=WORK,check=True)
assert set(out('diff','--cached','--name-only').splitlines())==set(staged)
subprocess.run(['git','commit','-m','feat(p6): add guarded SafeBox account STATUS operation'],cwd=WORK,check=True)
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=WORK,check=True)
print(json.dumps({'head':out('rev-parse','HEAD'),'manifest_rows':275,'adopted':8,'native':'UNRUN','phase_ready':False}),flush=True)
