"""Cache-only inverse-AST and declared file/pin proof. No product imports."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from build_format_key_candidate import BASE, OUT, PARTS, MAPS, PROPOSAL, part_symbols, write, sha

class NativeMap(ast.NodeTransformer):
    def __init__(self,mapping,modules):
        self.mapping=mapping
        self.modules=modules
    def visit_Name(self,n):
        return ast.copy_location(ast.Name(id=self.mapping.get(n.id,n.id),ctx=n.ctx),n)
    def visit_Attribute(self,n):
        if isinstance(n.value,ast.Name) and n.value.id in self.modules:
            part=self.modules[n.value.id]
            return ast.copy_location(ast.Name(id=MAPS[part].get(n.attr,n.attr),ctx=n.ctx),n)
        return self.generic_visit(n)
    def visit_FunctionDef(self,n):
        n.name=self.mapping.get(n.name,n.name)
        return self.generic_visit(n)
    def visit_ClassDef(self,n):
        n.name=self.mapping.get(n.name,n.name)
        return self.generic_visit(n)
    def visit_Constant(self,n):
        if isinstance(n.value,str) and n.value in self.mapping:
            n.value=self.mapping[n.value]
        return n

def dump(n):
    return ast.dump(n,include_attributes=False)

def name(n):
    if isinstance(n,(ast.FunctionDef,ast.ClassDef)):return n.name
    if isinstance(n,ast.Assign):return ast.unparse(n.targets[0])
    if isinstance(n,ast.AnnAssign):return ast.unparse(n.target)
    if isinstance(n,ast.TypeAlias):return n.name.id
    raise AssertionError(type(n))

def main():
    source=OUT/'source'
    target=ast.parse((source/'src/trader/admin/vault/fileformat.py').read_text())
    by_name={name(n):n for n in target.body if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.Assign,ast.AnnAssign,ast.TypeAlias))}
    details=[]
    reused=set()
    for part in PARTS:
        text=(BASE/f'src/trader_safebox/vault/{part}.py').read_text()
        mapping,modules=part_symbols(part,text)
        for original in ast.parse(text).body:
            if not isinstance(original,(ast.FunctionDef,ast.ClassDef,ast.Assign,ast.AnnAssign,ast.TypeAlias)):continue
            adapted=NativeMap(mapping,modules).visit(copy.deepcopy(original))
            key=name(adapted)
            actual=by_name[key]
            equal=dump(adapted)==dump(actual)
            assert equal,(part,name(original),key)
            details.append({'part':part,'original_name':name(original),'target_name':key,'normalized_ast_exact':equal,'original_ast_sha256':sha(dump(original).encode()),'adapted_ast_sha256':sha(dump(actual).encode())})
            reused.add(key)
    key_original=ast.parse((BASE/'src/trader_safebox/vault/vaultkey.py').read_text())
    key_actual=ast.parse((source/'src/trader/admin/vault/vaultkey.py').read_text())
    for t in (key_original,key_actual):
        t.body=t.body[1:]
        for n in ast.walk(t):
            if isinstance(n,ast.ImportFrom) and n.module:n.module=n.module.replace('trader_safebox.vault','trader.admin.vault')
    assert dump(key_original)==dump(key_actual)
    files={}
    for rel in PROPOSAL['exact_proposed_owned_paths']:
        p=source/rel
        raw=p.read_bytes()
        if p.suffix=='.py':compile(raw,str(p),'exec')
        files[rel]={'sha256':sha(raw),'bytes':len(raw)}
    added=sorted(set(by_name)-reused)
    assert added==['EntryRecord','FileKeys','VaultIndex','derive_intake'],added
    fixture=source/'tests/fixtures/vault/linux_vault_v1.json'
    assert sha(fixture.read_bytes())==PROPOSAL['shared_KAT']['sha256']
    report={'status':'CACHE_SOURCE_SYNTAX_AND_EXACT_SYMBOL_ADAPTATION_PROVED_NO_FUNCTIONAL_EXECUTION',
        'files':files,'parts':details,'reused_top_level_nodes':len(details),'new_top_level_bindings':added,
        'vaultkey_except_module_doc_namespace_ast_exact':True,'shared_fixture_byte_exact':True,
        'actions':{'product_imports':0,'tests_native_crypto':0,'tracked_writes':0}}
    write(OUT/'proof/source-ready-prestatic.json',json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'file_count':len(files),'reused_nodes':len(details),'new_bindings':added,'receipt_sha256':sha((OUT/'proof/source-ready-prestatic.json').read_bytes())}))
    for p in (source/'tests/unit/vault').glob('*.py'):
        t=ast.parse(p.read_text())
        strings=sorted({n.value for n in ast.walk(t) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('_') and not n.value.startswith('__')})
        print(p.name,strings)

if __name__=='__main__':main()
