from pathlib import Path
import json
import hashlib
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=ROOT/'.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106/recon-adoption-consumer-preflight/local-empty-census-v1/public-owner-constructor-v1'
p=Q/'CURRENT4_OUTER_RESULT.json'
d=json.loads(p.read_text(encoding='utf-8'))
assert d['state']=='TERMINAL' and d['qualified'] and d['host_identity_held'] and not d['owned_label_cids']
inner=d['inner']; report=inner['summary']['steps']['pytest-A']['report']
assert inner['head']=='048ef4b00e63123d3a8df6df04c28beec67f9f8d' and inner['qualified'] and inner['before']==inner['after']==[]
assert inner['image_before']==inner['image_after'] and report['outcomes']=={'passed':4} and not report['failures'] and not report['skips'] and report['deselected']==0
review={'reviewer':'Root01a187fc nonauthor','status':'CLOSED_ZERO_BLOCKING_BOUNDED_CONSTRUCTOR_COMPONENT','source_head':inner['head'],'reviewed':['actual14line producer delta and complete new83line tests','public store.intents cached owner constructor chain','original FULL/file/Writer callback guards preserved','exact frozen4 result and host/allsource/image/ownedCID retirement'], 'result_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'raw_log_sha256':inner['log_sha256'],'actual_passed':4,'limits':'Constructor metadata custody only; full native publisher/query/firstfill/sealed-cover/replay/aggregate/PAPER/H1-H5/default factory/ARM/full gates/phase acceptance remain open. No repeat4.'}
rp=Q/'ROOT_INDEPENDENT_REVIEW.json'; assert not rp.exists(); rp.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)==b''
subprocess.run(['git','merge','--ff-only','origin/main'],cwd=ROOT,check=True)
path=ROOT/'docs/HANDOFF.md'; prior=path.read_bytes(); text=prior.decode('utf-8')
old='Source048ef4 now uses original public store.intents.owner metadata without Core-loop Writer wait; new2+affected2 FIRST4 pending under one slot.'
new='Source048ef4 uses original public store.intents.owner cached metadata without Core-loop Writer wait; new2+affected2 FIRST4 strictPASS4 raw3e2b7f891370187898740d61dcf563d2a38eb57d7c98629988bca6b05efd828f/full2476/ZIP64a9446a/allguardsheld/ownCID0. Root actual source/new-tests/result review CLOSED0 SHA'+hashlib.sha256(rp.read_bytes()).hexdigest()+', public-owner-constructor-v1/ROOT_INDEPENDENT_REVIEW.json. No4 replay; source is released to complete actual publisher integration.'
assert text.count(old)==2
text=text.replace(old,new)
addition=' ANSWER 2026-11-07 09:24 AST TO CLAUDE: Read lesson14 in actual AGENTS and received N13 note closure; no duplicate repair. Signature contract point before source: VenueBundle requires real nonempty lanes+Guard, current eager factory throws globally. Staged registry must retain every connected native venue/account seed as UNKNOWN when its genuine lane cannot be constructed, while other valid venues keep original independent startup; never drop exposure, substitute Binance plans, dummy Guard/StartLane or replace accounts. Please specify exact construction/failure semantics in SIGNATURES-MV21-STAGED.md for UID/P6 agreement. Runtime signatures still pending; ownership unchanged. Actual original Source constructor4 now passed and Root review closed; P6 continues full publisher. Root total Docker use <=2.'
lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **ROOT latest live producer reply CURRENT:') or line.startswith('| ROOT latest live producer reply |'):
        if line.endswith(' |'):
            lines[i]=line[:-2]+addition+' |'
        else:
            lines[i]=line+addition
text='\n'.join(lines)+'\n'
assert text.count(addition)==2 and path.read_bytes()==prior
path.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: accept native loop constructor and answer staged registry failure semantics'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0]==head
print('PUSHED',head,'IR',hashlib.sha256(rp.read_bytes()).hexdigest())
