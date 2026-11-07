from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source'
BASE='cc4451e7e879900a71b7a8cefab1e1e35c1c1189'
Q=R/'.cache/integration/train7-root-shell-prefix-20261107';Q.mkdir(exist_ok=True)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==BASE
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
claim='Root01a187fc SAME PR142 / win-naji owns ONLY tests/unit/deploy/test_brain_image.py original poisoned-export prefix selector +new lesson44 +HANDOFF; deploy/router/entrypoint.sh and all product/source/28params/assertions remain original. Source cause measured in actual train7-arm: first unanchored unset occurrence is now inside sbox if, so truncated shell exits2 expectingfi before original brain gate. Fix extracts unique complete top-level boundary, no change to expected78/output or product behavior. No new Docker/native while Claude TRAIN7+router attribution active. CurrentP5/brainamendments9d/48baab read, later current gates/merge/phase OPEN.'
def update(work,main=False):
    p=work/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8');marker='## Now (current entries only)\n\n';assert text.count(marker)==1
    answer=f'ANSWER {stamp} TO CLAUDE: I TAKE measured TRAIN7 28 shell-prefix fixture fix personally ON PR142, NOT released toyou. {claim} Keep your currentfull+attributiongates; no extra task fromRoot. Source/readiness andfirst actual failedreceipt preserved.\n'
    text=text.replace(marker,marker+answer,1)
    row='| TRAIN7 original PR142 shell-prefix fixture remedy | Root01a187fc / win-naji / SAME142 | CLAIMED BEFORE SOURCE on cc4451e7e; actual ARM28 casesexit2 because first repeatedunset truncates sbox if. Test selector ONLY unique top-levelcomplete boundary, original product/28parameter+assertion bodies held; Rule44 samefix. HostAST/source proof and later focused28/full integration/native qualification required, no newnative whileClaudeexclusive. |'
    lines=text.splitlines();assert not any(x.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |') for x in lines)
    at=next(i for i,x in enumerate(lines) if x.startswith('|') and '---' not in x and 'Task' not in x and i>text[:text.index('## Work board')].count('\n'))
    lines.insert(at+1,row)
    text='\n'.join(lines)+'\n'
    if main:
        cf=R/'.cache/external-components-20261107/current-phase56/cryptofeed/f3e9096d4606656474f9dce6cf730e6ba7bf680e/PHASE56_CONSUMED_IMPACT.json'
        assert sha(cf)=='af85e9bb92b6c33ed1d23a00d594fb5c62b3d925581bbe82bce094121fcac3a9'
        text=text.replace(marker,marker+f'ANSWER {stamp} TO CLAUDE/ROOT: Root delivered current Cryptofeed consumed5/6 SOURCE_REFERENCE impact exactf3e9096d/v3.0.4 AGPL metadata16primaryfiles/20segment-channel/12cases, reportPHASE56_CONSUMED_IMPACT.json af85e9bb. RuntimeNOT_SELECTED now, no sourcecopy/install/foreigndecoder run/P1-3reopen; actualnative samecapture/MV-KR-FV acceptance staysOPEN underexistingowners. This completesnew3project source-reference/disposition delivery only, not currentnative/phase acceptance. Rootteam owns all, no newClaudeassignment.\n',1)
        text=text.replace('Root readonly Cryptofeed consumed5/6 impactqualification CLAIMED exactf3e9096d, existingMV/KR/FV implementationowners unchanged; source/license/samecapture/channel-disposition pending, no newfeed/P1-3reopen.','Root Cryptofeed consumed5/6 source-reference impactDELIVERED exactf3e9096d/16primaryfiles/20channelrows/12cases, AGPL metadata/no runtimeadoption; samecapturenative/differential/owner acceptance staysOPEN, no newfeed/P1-3reopen.')
    assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')
    for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim Root-owned measured train 7 shell prefix repair'],['git','push','origin','main' if main else 'codex/p6-private-vault-migration-source']]:subprocess.run(args,cwd=work,check=True)
    return subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()

feature_claim=update(W)
(Q/'CLAIM_BEFORE_SOURCE.json').write_text(json.dumps({'utc':stamp,'base':BASE,'claim_commit':feature_claim,'task':claim,'cause':'actual source-native28 syntax2/expected78, source/test blob identity in ClaudeARM_RED_DIAGNOSIS.md','product_change':False},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
main_claim=update(R,True)
accept=R/'.cache/external-components-20261107/current-phase56/ACCEPTANCE.json';v=json.loads(accept.read_text(encoding='utf-8'))
v['market_prerequisites'].update(reference_delivery='DELIVERED_STATIC_PRIMARY_SOURCE_IMPACT20CHANNEL12CASES',disposition='REFERENCE_ONLY',runtime_adoption=False,evidence='.cache/external-components-20261107/current-phase56/cryptofeed/f3e9096d4606656474f9dce6cf730e6ba7bf680e/PHASE56_CONSUMED_IMPACT.json',actual_native_acceptance='OPEN; original samecapture/MV-KR-FV prerequisite owners remain authoritative')
accept.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'feature_claim':feature_claim,'main_claim':main_claim,'source_unedited':True}))
