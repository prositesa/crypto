"""Freeze the exact twelve cache outputs and bounded source-only proof."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import sys
import difflib

sys.path.insert(0,str(Path(__file__).resolve().parent))
from build_format_key_candidate import BASE, OUT, ROOT, PROPOSAL, sha, write
from port_format_tests import TEST_PART, TEST_RENAME, STATIC, imports_and_attributes

def dump(n):return ast.dump(n,include_attributes=False)

def main():
    proof=OUT/'proof'
    checks=json.loads((proof/'source-ready-prestatic.json').read_text())
    assert json.loads((proof/'static/diagnostics.json').read_text())==[]
    target=ast.parse((OUT/'source/src/trader/admin/vault/fileformat.py').read_text())
    added={n.name:ast.get_source_segment((OUT/'source/src/trader/admin/vault/fileformat.py').read_text(),n) for n in target.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in {'FileKeys','derive_intake'}}
    function_proof=[]
    assertions=0
    static_changes=[]
    for name in TEST_PART:
        old=(BASE/f'tests/safebox/vault/{name}.py').read_text(encoding='utf-8')
        mapped=imports_and_attributes(old)
        if name=='test_entry_payload':
            mapped=mapped.replace('frame.f_code.co_name == "_refuse"','frame.f_code.co_name == "_value_refuse"').replace('own_frames == ["seal_value", "_refuse"]','own_frames == ["seal_value", "_value_refuse"]')
        expected={n.name:n for n in ast.parse(mapped).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
        path=f'tests/unit/vault/{TEST_RENAME.get(name,name)}.py'
        actual={n.name:n for n in ast.parse((OUT/'source'/path).read_text(encoding='utf-8')).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
        for key,node in expected.items():
            if name in STATIC and key==STATIC[name][0]:
                static_changes.append({'path':path,'function':key,'reason':'Intentional single-file placement: exact original function-group closure replaces obsolete split-module import assertion; new whole-module sole-importer check additionally pins all allowed imports.'})
                continue
            if dump(node)!=dump(actual[key]):
                print('\n'.join(difflib.unified_diff(ast.dump(node,include_attributes=False,indent=2).splitlines(),ast.dump(actual[key],include_attributes=False,indent=2).splitlines())))
                raise AssertionError((path,key))
            count=sum(isinstance(x,ast.Assert) for x in ast.walk(node))
            assertions+=count
            function_proof.append({'path':path,'name':key,'mapped_ast_exact':True,'assertions':count})
    imports=[ast.unparse(n) for n in target.body if isinstance(n,(ast.Import,ast.ImportFrom))]
    errors=next(n for n in target.body if isinstance(n,ast.ImportFrom) and n.module=='trader.admin.vault.errors')
    key_imports=next(n for n in target.body if isinstance(n,ast.ImportFrom) and n.module=='trader.admin.vault.vaultkey')
    existing_new12={rel:(Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')/rel).exists() for rel in PROPOSAL['exact_proposed_owned_paths']}
    assert not any(existing_new12.values()),existing_new12
    source_pins={rel:{'sha256':sha((OUT/'source'/rel).read_bytes()),'bytes':(OUT/'source'/rel).stat().st_size} for rel in PROPOSAL['exact_proposed_owned_paths']}
    receipt={
      'status':'EXACT12_CACHE_SOURCE_FROZEN_RUFF_GREEN_ACTUAL_WT_MYPY_AND_NATIVE_PENDING',
      'author':'/root/kr4_review',
      'claimed_task_head':'eae31ad8','canonical_claim':'8062de1','sync_release':'18172 EXIT0 up4/down0/conflicts0',
      'proposal_sha256':'ec2701f6cdeba87f52928c0ff4f041681c2bb206a3b2188564369e9f5c4c22e9',
      'cache_source':str(OUT/'source'),'root_apply_only_to_claimed_WT':True,
      'claimed_WT':'C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO',
      'paths_absent_before_application':existing_new12,
      'files':source_pins,
      'inverse_AST':{'source_proof':str(proof/'source-ready-prestatic.json'),'sha256':sha((proof/'source-ready-prestatic.json').read_bytes()),'reused_nodes':94,'parts':checks['parts'],'vaultkey_all_bodies_except_namespace_module_doc_exact':True},
      'only_new_production_bindings':{'EntryRecord':'alias to original _EntryRecord','VaultIndex':'alias to original _VaultIndex',**added},
      'declared_imports':imports,'error_API':[n.name for n in errors.names],'key_API_imports':[n.name for n in key_imports.names],
      'dependency_errors':{'path':'transaction-owner-candidate/src/trader/admin/vault/errors.py','sha256':'dcdb5bae4ba24c8660d57b6f4e01871ad022d9b289a6519165140369b7a2992d','owner':'/root/handoff_audit','no_edits_by_this_author':True},
      'test_function_inverse_proof':function_proof,'mapped_exact_functions':len(function_proof),'preserved_assertions_in_exact_functions':assertions,'intentional_static_layout_changes':static_changes,
      'other_new_test_logic':'25 source-enumerated expected cases:5 sharedKAT,3roles,1equal-role identity,7closed problems,6invalidintakes,1capture-before-derive,1safe foreignfailure,1soleimporter. Not actual pytest collection or acceptance.',
      'shared_KAT_byte_exact':'dd445f21883c95a05dfbaccf79b2dd11e0b73e6174cdac24a9e95571747c675b',
      'checks':{'syntax':'11 Python files compile via stdlib only','Ruff':'11 logical owned paths GREEN; exact config/per-file rules, JSON logs under proof/static','format':'11 formatted; AST proof afterward','mypy':'ONE initial cache context run RED11:2 existingconsole +9 new ASTtest annotation issues;9 corrected, not rerun. ROOT instructed actualWT check after apply; historical mirror not acceptance.','functional_native':'0; no old1429 replay, no crypto invocation'},
      'known_limits':['This component is not public FileVault/CRUD/init/rotate/backup/restore/processprotection or completedL6.','SAFE_BOX frozen runtime/ARM/manifest debts unchanged; A3 core copy has no crossimports.','No test/source helper import is evidence of actual program CLI adoption.','Mypy and native namespace/adoption acceptance remain pending coherent ROOT checkpoint.'],
      'exact_NEXT':'ROOT apply reviewed exact12+frozen errors dependency to claimed WT, run actual scoped mypy11 (known console baseline handled separately) then coherent checkpoint/native necessary adopted namespace controls; no old SI3 campaign replay.',
      'actions':{'tracked_writes':0,'Git_docs':0,'product_imports':0,'tests_native_crypto_network_credentials':0,'cache_static_context_run_once_preserved':True}
    }
    out=proof/'source-ready.json'
    assert not out.exists(),'Frozen receipt never overwritten'
    write(out,json.dumps(receipt,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'receipt':str(out),'sha256':sha(out.read_bytes()),'functions_exact':len(function_proof),'assertions':assertions,'static_rewrites':len(static_changes),'source_pins':source_pins},indent=2))

if __name__=='__main__':main()
