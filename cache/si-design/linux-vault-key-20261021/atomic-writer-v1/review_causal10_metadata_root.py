"""Reconstruct ten bounded mutants in memory, validate exact source and passed target IDs."""
import ast
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent; sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest(); load=lambda p:json.loads(p.read_bytes())
metadatafile=here/'causal10-finite-metadata-01a16039.json'; assert sha(metadatafile)=='9a0bc6377b385456978c1c4ab21f68d09203dc1d9869b265aec26c2d4ae1eda1'
metadata=load(metadatafile); source=here/'source/src/trader_safebox/vault/filevault.py'; test=here/'source/tests/safebox/vault/test_atomic_file_replace.py'
assert sha(source)==metadata['source_sha256'] and sha(test)==metadata['test_sha256']
assert sha(here/'runtime53-four-union-completed-root-audit.json')=='d13a3fbd6945e12c524cad10ed6c68fadf5b33f8962d396f8487aca8925dcd0a'
assert sha(here/'completed-runtime-packet-independent-peer-r11-v1.json')=='d01503ad20ccf4fa5c85aeefaf238a3b1c0faf6fba1e43b1db2528f410267835'
baseline=load(here/'runtime53-four-union-completed-root-audit.json'); ids=set(baseline['same_actual_canonical_ids_each_leg'])
text=source.read_bytes().decode('utf-8'); lines=text.splitlines(keepends=True); tree=ast.parse(text)
oldtree=ast.parse((here.parent/'authenticated-reader-v1/source/src/trader_safebox/vault/filevault.py').read_bytes())
oldfunctions={n.name:ast.dump(n,include_attributes=False) for n in ast.walk(oldtree) if isinstance(n,ast.FunctionDef)}
functions={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
omit=lambda tr,name:[ast.dump(n,include_attributes=False) for n in tr.body if not (isinstance(n,ast.FunctionDef) and n.name==name)]
rows=[]; assert len(metadata['mutants'])==10 and len({r['id'] for r in metadata['mutants']})==10
for row in metadata['mutants']:
    name=row['only_function']; assert name not in oldfunctions
    fn=functions[name]; assert fn.lineno==row['source_start_line'] and fn.end_lineno==row['source_end_line']
    original=''.join(lines[fn.lineno-1:fn.end_lineno]); assert original.count(row['old_segment'])==1
    changed=original.replace(row['old_segment'],row['new_segment'],1)
    mutant=''.join(lines[:fn.lineno-1])+changed+''.join(lines[fn.end_lineno:])
    digest=hashlib.sha256(mutant.encode()).hexdigest(); assert digest==row['mutant_reconstructed_raw_sha256']
    mt=ast.parse(mutant); assert omit(mt,name)==omit(tree,name)
    mf={n.name:ast.dump(n,include_attributes=False) for n in ast.walk(mt) if isinstance(n,ast.FunctionDef)}
    assert all(mf[n]==d for n,d in oldfunctions.items())
    assert row['unchanged_final_test_nodeid'] in ids and len(row['existing_baseline'])==4
    assert all(b['target_observed_passed_in_closed_union'] for b in row['existing_baseline'])
    rows.append({'id':row['id'],'only_function':name,'mutant_sha256':digest,'unchanged_passed_target':row['unchanged_final_test_nodeid'],'whole_other_AST_and_old15_exact':True})
assert sha(source)==metadata['source_sha256'] and sha(test)==metadata['test_sha256']
out=here/'causal10-metadata-completed-root-review.json'; assert not out.exists()
out.write_text(json.dumps({'status':'ROOT_CLEAR_EXACT_FINITE10_IN_MEMORY_RECIPES_FOR_SEPARATE_EXECUTION_RELEASE','metadata_sha256':sha(metadatafile),'source_sha256':sha(source),'test_sha256':sha(test),'rows':rows,'mutant_source_files_written':0,'functional_or_collection_execution':0,'baseline_reruns_required':0,'credit':'Only exact selected actual target call-phase functional FAILED with setup/teardown passed and no import/collection error. All source/test/dependency bytes exact except declared mutant function. Surviving/equivalent variant gets no credit; no test relaxation or arbitrary additional mutants.','next':'After frame4 terminal, root may release finite10 AMD64-B only sequential/MAXONE; existing target PASS witnesses reused from closed53x4. No original baseline or old suites rerun, no publicwriter/actualSI3 adoption.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out),'finite_in_memory_mutants':10,'new_runtime':0}))
