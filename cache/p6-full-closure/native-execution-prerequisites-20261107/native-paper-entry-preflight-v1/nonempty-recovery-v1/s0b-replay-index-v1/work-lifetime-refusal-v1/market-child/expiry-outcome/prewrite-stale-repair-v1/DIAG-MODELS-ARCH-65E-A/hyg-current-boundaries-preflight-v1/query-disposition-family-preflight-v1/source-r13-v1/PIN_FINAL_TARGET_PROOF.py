from pathlib import Path
E=Path(__file__).parent
p=E/'PROVE_TARGET_AND_SELECTORS.py';(E/'PROVE_TARGET_AND_SELECTORS_FIRST.py').write_bytes(p.read_bytes());(E/'TARGET_HYG_AST_PROOF_FIRST.json').write_bytes((E/'TARGET_HYG_AST_PROOF.json').read_bytes())
t=p.read_text(encoding='utf-8');needle="'all_other_stable_findings_exact':True,";replace=needle+"'source_pins':{name:{prefix:hashlib.sha256((E/prefix/name).read_bytes()).hexdigest()for prefix in('original','candidate')}for name in files},"
assert t.count(needle)==1;p.write_text(t.replace(needle,replace),encoding='utf-8')
