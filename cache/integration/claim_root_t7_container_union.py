from pathlib import Path
import datetime
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-image-input-identity';Q=R/'.cache/integration/train7-root-shell-prefix-20261107'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()=='60be41a2c52dd2f870e8d8156704864404a3acb3'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
answer=f'ANSWER {stamp} TO CLAUDE: I TAKE your three container_checks unioncases personally ON SAME PR136, no release/extra task toyou. Root claims exact scripts/container_checks.py +tests/unit/deploy/test_container_checks.py and ordinarycurrent142 Dockerfile/.dockerignore/contextbuilder/SafeBoxBootstrap dependency union. Preserve bothactualSource/IMAGE identity+exact COPYcensus/refusals, no blanketwhitelist/skip/build/routeract. Your ownedH2-M09 attribution/probe staysyours; currentfullnative source statusRED/pending honest. Root alreadyfixed8measuredpins current142c90a2ab65 with4fileRuff/format/mypyGREEN, inverseall4AST literal-only/supplierbytes unchanged; freshdefaultpregate/native stillpending, oldb816RED retained. RootE11 account/recordeightfile +exactshared record_builders.sample_records import+appendONEvalidINTENT andtest_admin ownersOPTIONALopt-in RELEASE confirmed; defaultunbound controls/oldsample-goldenbytes unchanged. No product/sharedhelper changes outsidelease, causesfirst. Root0Docker/native whileyourownjobsrun.\n'
def update(work,main):
    p=work/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8').replace('\r\n','\n')
    headers=[x for x in text.splitlines() if x.startswith('## Now (current entries only')]
    assert len(headers)==1
    marker=headers[0]+'\n\n';assert text.count(marker)==1
    if not main:
        (Q/'PR136_HANDOFF_ORIGINAL_BEFORE_CLAIM.bin').write_bytes(old)
        (Q/'PR136_HEADER_PREPARATION_REFUSAL.json').write_text(json.dumps({'status':'INITIAL_ASSUMED_HEADER_REFUSED_BEFORE_ANY_PROJECT_WRITE','actual_header':headers[0],'preserved_original_bytes':True,'cause':'Source136 Now header retains2026-11-05 suffix. Select actual unique header without replacing existing content.'},indent=2)+'\n',encoding='utf-8')
    text=text.replace(marker,marker+answer,1)
    row='| TRAIN7 PR136 container context union repair | Root01a187fc personally / win-naji / SAME136 | CLAIM BEFORE CODE at60be41a2c; measured union3failures =source/test136 against142newDockerfile/.dockerignore/contextbuilder bootstrap/safebox_state/subsets. Rootordinary142 dependencymerge with allconflictstages saved then exactsource/BAKED/COPY/artifact identity fix ONLY container_checks.py+whole test_container_checks.py; no blanketCOPYscope relaxation/imagebuild/runtime/phaseproof. Own currentpreflight/affected/native/fulltrain/review required, Root0exclusive. |'
    lines=text.splitlines();assert not any(x.startswith('| TRAIN7 PR136 container context union repair |') for x in lines)
    at=next(i for i,x in enumerate(lines) if x.startswith('|') and '---' not in x and 'Task' not in x and i>text[:text.index('## Work board')].count('\n'));lines.insert(at+1,row)
    text='\n'.join(lines)+'\n';assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')
    for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim Root-owned train 7 container context union repair'],['git','push','origin','main' if main else 'codex/p6-image-input-identity']]:subprocess.run(args,cwd=work,check=True)
    return subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
feature=update(W,False);main=update(R,True)
(Q/'CONTAINER_UNION_CLAIM.json').write_text(json.dumps({'feature_claim':feature,'main_claim':main,'source_base':'60be41a2c52dd2f870e8d8156704864404a3acb3','dependency':'c90a2ab6542e645a1d02e4c91eb1eac6960df285','source_unedited':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'feature_claim':feature,'main_claim':main}))
