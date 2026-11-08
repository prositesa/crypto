from pathlib import Path
import ast, datetime, hashlib, json, subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-paper-funding'; Q=R/'.cache/integration/funding44-native-window/source-field-remedy-v1'
source=W/'src/trader/admin/ctl/market_source.py'; funding=W/'src/trader/sys/service/paper_funding.py'; original=(Q/'ORIGINAL_market_source.py').read_text(encoding='utf-8'); old=(Q/'ORIGINAL_paper_funding.py').read_text(encoding='utf-8'); new=funding.read_text(encoding='utf-8'); assert source.read_text(encoding='utf-8').startswith(original)
def nodes(s):
    t=ast.parse(s); result={}
    for n in t.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)): result[n.name]=ast.dump(n,include_attributes=False)
        elif isinstance(n,ast.ClassDef):
            for f in n.body:
                if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)): result[n.name+'.'+f.name]=ast.dump(f,include_attributes=False)
    return result
a,b=nodes(old),nodes(new); changed=[k for k in a if a[k]!=b[k]]; assert changed==['_check','NativePaperFunding.__init__']
source_a,source_b=nodes(original),nodes(source.read_text(encoding='utf-8')); assert all(source_a[k]==source_b[k] for k in source_a)
proof=json.loads((Q/'SOURCE_PROOF.json').read_text(encoding='utf-8')); proof.update({'final_files':{str(p.relative_to(W)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in [source,funding,W/'tests/unit/service/test_paper_funding.py']},'old_source_functions_exact':len(source_a),'funding_only_changed_functions':changed,'statics':'Ruff full +format +mypy2 GREEN; I001-onlysort before fullcheck, no RUF100/noqa mutation','grade':'SOURCE_AND_STATIC_ONLY_NATIVE_REMEDY_UNRUN'})
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8'); digest=hashlib.sha256((Q/'SOURCE_PROOF.json').read_bytes()).hexdigest()
p=W/'docs/HANDOFF.md'; oldhf=p.read_text(encoding='utf-8'); now=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC'); line=f'ANSWER {now} TO E11/CLAUDE/ROOT: SAME162 sourcefield-order remedy authored after actualoriginal4native CLEAN RED4. DefiningSource EOF captures original storage descriptor/MRO fieldnamespaces; ctor and current check call captured sourcefence BEFORE any Source field/property getter. Allold Source byteprefix/functions exact; Funding only _check/constructor guards changed; test4+money/clock/age/history unchanged. Proof{digest}; Ruff/fullformat/mypy2GREEN. CurrentPG/independent integrated delta review/failed4+affectednative next, no acceptance/default/phaseclaim.'
newhf=oldhf.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
lines=newhf.splitlines(); ids=[i for i,x in enumerate(lines) if x.startswith('| P5 PAPER owned native funding facts |')]; assert len(ids)==1
lines[ids[0]]='| P5 PAPER owned native funding facts | Root01a187fc author / E11 independent review / win-naji / SAME PR162 draft | Actual44distinct newARM retained; original4sourcefield controls CLEAN RED4 prove getter-before-fence. Narrow Source EOF originalstorage/fieldnamespace guard +Funding ctor/current before-field checks authored, no financial math/age/history/clock/test change. AlloldSource byteprefix/AST exact; Ruff/fullformat/mypy2GREEN. CurrentPG and independent delta review/failed4+affectednative pending; oldwholeARCH failure UIDowned, H1H5/currentunion/fullgates/default/merge/deploy/phaseOPEN. |'
newhf='\n'.join(lines)+'\n'; assert p.read_text(encoding='utf-8')==oldhf;p.write_text(newhf,encoding='utf-8')
for args in [('add','src/trader/admin/ctl/market_source.py','src/trader/sys/service/paper_funding.py','AGENTS.md','docs/HANDOFF.md'),('commit','-m','fix: reject changed original Source fields before funding access'),('push','origin','HEAD')]:subprocess.run(['git',*args],cwd=W,check=True)
print('HEAD',subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip(),'PROOF',digest)
