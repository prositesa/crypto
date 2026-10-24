from pathlib import Path
import hashlib
import json
import subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/continuation-20261024'
authority=root/'.claude/worktrees/project-status-remaining-dd262f/.cache/si-impl/SI1/candidate'
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=(authority/'adoption.json').read_bytes();assert sha(raw)=='6b91b54e1a28930d275c10d57c64b9623b89a9cbec272bca7f3aa3e7e5e41db1'
adoption=json.loads(raw)
paths=adoption['adopt_paths']+['src/trader_safebox/data/allowlist/kraken.json','scripts/linux_gate.py']
tree=root/'.claude/worktrees/codex-phase4-integration'
pre={p:sha((tree/p).read_bytes()) if (tree/p).exists() else None for p in paths}
assert all(pre[p] is None for p in adoption['adopt_paths'] if p!='src/trader_safebox/data/MANIFEST.toml')
out=cache/'phase4-guard-dependency';out.mkdir(exist_ok=True)
claim={'status':'CLAIM_BEFORE_SOURCE_EDIT','author':'Codex01a16a93/root + mv14c_review; win-naji; PR9','authority':str(authority),'authority_adoption_sha256':sha(raw),'scope':paths,'preimages':pre,'purpose':'Resolve P4AMD8 frozen guard dependency from original saved implementation on existing integration review branch; additive existing manifest and ARM registration. Keep original frozen bytes, use real SI2 Kraken data never stub. No LIVE/router/automatic main merge. Review source/old RED/focused current integration before acceptance.','policy':'Reviewable pre-GO-LIVE source draft under normal lead flow (SI plan5.1 law5 line1594); saved adoption review conditions and future SAFE_BOX approval requirements preserved in evidence, never claimed satisfied by same-vendor agents. Main remains user controlled.'}
p=out/'claim-before-code.json';assert not p.exists();p.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: CLAIM P4 AMD8 ORIGINAL GUARD DEPENDENCY BEFORE EDIT.
  Existing SI1 saved candidate/adoption6b91b54e from stopped review worktree is recoverable;
 14declared new guard/data/test files absent in PR9, only MANIFEST existing. Scope includes
 those15declared paths, real SI2allowlist/kraken.json(e5b588ce,NEVERstub), scripts/linux_gate.py
 additive ARM path. Exact fullpath preimages: phase4-guard-dependency/claim-before-code.json.
 ROOT owns source adoption/sharedMANIFEST/ARM/docs; mv14c_review source gap/compatibility audit.
 Preserve original frozen75f67054 and old421GREEN/1110PASS+1RED raw evidence; inspect actual
 failure/import boundary and two source reviews before accepting. Same pre-GO-LIVE normal
 lead review flow(SI5.1:1594), PR9 draft only; no futureSAFE_BOX cross-vendor approvals claimed.
 Kernel/data/Frozen AMD8 dependency only; later SI5/6/7/9 services/deploy are not pulled in.
 Separate required H4 scope reconciliation recovered MV0/MV1 originals/amendments and KR0/KR12
 prerequisites; map/executecurrentoriginals without donating historical kills. first753aec46a30
 accepted bounded proofs. RemainingR0native/finalH4/V stillOPEN. No mainmerge/router/LIVE.
'''
message=out/'claim-message.txt';message.write_text('docs: claim original Phase4 frozen guard dependency before source adoption\n',encoding='utf-8')
records=[]
for current,branch in [(root,'claude/project-status-remaining-dd262f'),(tree,'codex/phase4-integration')]:
    def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=current,text=True,encoding='utf-8').strip()
    assert git('branch','--show-current')==branch and not git('status','--porcelain=v1')
    p=current/'docs/HANDOFF.md';text=p.read_text(encoding='utf-8')
    marker=next(x for x in text.splitlines() if x.startswith('## Now ('))+'\n'
    assert 'CLAIM P4 AMD8 ORIGINAL GUARD DEPENDENCY BEFORE EDIT' not in text
    text=text.replace(marker,marker+block,1)
    text+='\n| P4 AMD8 frozen guard dependency adoption | win-naji; Codex01a16a93 ROOT / mv14c_review; PR9 | CLAIMED original SI1 fifteen paths +realSI2 Kraken data+ARM registration; preimages frozen beforeedit. Reviewdraft only, nofutureSAFE_BOX approvals/mainmerge/router/LIVE. |\n'
    p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=current,check=True)
    assert git('diff','--cached','--name-only')=='docs/HANDOFF.md'
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-F',str(message)],cwd=current,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=current,check=True)
    records.append({'branch':branch,'head':git('rev-parse','HEAD')})
(out/'claim-checkpoints.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'checkpoints':records,'scope':len(paths),'preimages':pre}),flush=True)
