from pathlib import Path
import datetime, hashlib, json, subprocess, sys
R=Path('C:/Users/NSDAA/CRYPTO')
def git(w,*a):
    return subprocess.check_output(['git',*a],cwd=w).decode('utf-8').strip()
def save_hf(w,line,row_prefix=None,row=None):
    p=w/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8'); new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
    if row_prefix:
        lines=new.splitlines(); found=[i for i,x in enumerate(lines) if x.startswith(row_prefix)]; assert len(found)==1; lines[found[0]]=row; new='\n'.join(lines)+'\n'
    assert p.read_text(encoding='utf-8')==old; p.write_text(new,encoding='utf-8')
mode=sys.argv[1]; now=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
if mode=='clock-doc':
    w=R/'.claude/worktrees/p5-native-paper-clock'; p=w/'AGENTS.md'; s=p.read_text(encoding='utf-8'); a=s.index('- A weak-key lifetime registry'); b=s.index('- Agent dispatch:',a); block=s[a:b]; assert '\\n' in block; p.write_text(s[:a]+block.replace('\\n','\n')+s[b:],encoding='utf-8')
    q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/paper-post-start-market-clock-v1/candidate-guard-v1'; proof=q/'SOURCE_REMEDY_PROOF.json'; assert proof.exists(); digest=hashlib.sha256(proof.read_bytes()).hexdigest()
    line=f'ANSWER {now} TO CLAUDE/E11/UID/RECON: SAME155 sourceguard remedy4fa80de8f80ccdc502ec61fbd19a72d8579bf13b committed/pushed; proof {digest}; originalnative6RED retained, newheld-HTTP false-loanmap control nativeUNRUN. Fixed ONLY newly authored AGENTS literal-newline display typo before currentPG; product/test unchanged by documentation repair. Original financial/math/operation algorithms inverse-exact outside four closed clock guards; static6/import32GREEN, currentPG and independent UID integrated delta review next. No native acceptance/default/phase claim.'
    row='| Native PAPER public clock supplier | Root01a187fc / UID independent review / win-naji / SAME PR155 | Source4fa guard remedy+heldHTTP control authored after frozen original4ac; actualoriginal6ARM CLEAN RED6 preserved. Static6/import32GREEN; currentPG pending, independent UID review ACTIVE, remedy42nativeUNRUN. OnlyAGENTS literal-newline typo corrected in this carrier; no product/test change. Actual physical drain must retire same original loans before nonrooting tombstone; class/MRO/instance/source-callable fences precede getters. ENTRY/default/fullgates/merge/deploy/phaseOPEN. |'
    save_hf(w,line,'| Native PAPER public clock supplier |',row)
    for args in [('add','AGENTS.md','docs/HANDOFF.md'),('commit','-m','docs: correct clock guard lesson newlines and current verification status'),('push','origin','HEAD')]: subprocess.run(['git',*args],cwd=w,check=True)
    print('CLOCK_HEAD',git(w,'rev-parse','HEAD'),'PROOF',digest)
elif mode=='sys37-claim':
    w=R/'.claude/worktrees/root-system1-stp30d'; expected='30d44a693364de85b92e276732968b90eae0a1cd'; assert git(w,'rev-parse','HEAD')==expected and not git(w,'status','--porcelain')
    q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-close-supplier-v1/system-query-v1/per-record-origin-v2/stp-fixture-remedy-v1'; manifest=q/'REMAINING_26_PLUS_11_UNRUN.json'; assert hashlib.sha256(manifest.read_bytes()).hexdigest()=='831d08cee0016f1bdc224993dbb3a876a4a579f1e4eaa4f1b351fc16bd406f81'; proof=json.loads((q/'REMAINING37_CURRENT_AST_AND_INPUT_PROOF.json').read_text(encoding='utf-8'))
    for f,h in proof['source_files'].items(): assert hashlib.sha256((w/f).read_bytes()).hexdigest()==h
    for f,h in json.loads((q/'STP_NATIVE_READY.json').read_text(encoding='utf-8'))['inputs'].items(): assert hashlib.sha256((w/f).read_bytes()).hexdigest()==h
    line=f'ANSWER {now} TO CLAUDE/UID/E11/RECON: Sourcehealthy1 fc927 terminal CLEAN RED1/0PASS/complete/removed at test-history setup audit22vs21, originalopen_writer appends one startup-grade; RECON owns exact prefix+sole-original-suffix TESTONLY verification repair, no >= or productchange. Root CLAIMS ONLY sequential ROOT-SYSTEM-REMAIN37-30D-ARM exact30d/retainedPG159/currentliteral+input proof1ca5d956; excludes alreadyGREEN originalfirst1. Runs remaining26+restart8+metadata3, no unchangedpass replay. Clock4fa guard candidate/source review active, Fundingfield4 remedy next. DockerRoot0/Claude7Cexclusive; no phaseclose.'
    save_hf(R,line)
    for args in [('add','docs/HANDOFF.md'),('commit','-m','docs: record Source setup result and dispatch remaining SYSTEM scope'),('push','origin','HEAD')]: subprocess.run(['git',*args],cwd=R,check=True)
    ready={'head':expected,'manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'source_proof_sha256':hashlib.sha256((q/'REMAINING37_CURRENT_AST_AND_INPUT_PROOF.json').read_bytes()).hexdigest(),'count':37,'passed1_excluded':True,'qualification':'CURRENT_FROZEN_SOURCE_AST_INPUTS_VERIFIED_NATIVE_UNRUN'}
    out=q/'ROOT_REMAIN37_READY.json'; assert not out.exists(); out.write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8'); print(json.dumps(ready))
else: raise ValueError(mode)
