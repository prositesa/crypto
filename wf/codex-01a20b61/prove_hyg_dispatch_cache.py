from __future__ import annotations
import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO');OUT=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61/dispatch'
meta=json.loads((OUT/'PREPARATION.json').read_bytes());static=json.loads((OUT/'STATIC-v1.json').read_bytes())
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
DUMP=lambda node:ast.dump(node,include_attributes=False)
def fn(tree: ast.Module,name: str) -> ast.FunctionDef:
    return next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
def cls(tree: ast.Module,name: str) -> ast.ClassDef:
    return next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==name)
def by_name(tree: ast.Module,name: str) -> ast.stmt:
    return next(n for n in tree.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==name)
def restore_imports(old: ast.Module,new: ast.Module) -> None:
    for node in list(new.body):
        if isinstance(node,ast.ImportFrom) and node.module=='types' and [a.name for a in node.names]==['MappingProxyType']:
            assert not any(isinstance(n,ast.ImportFrom) and n.module=='types' for n in old.body)
            new.body.remove(node)
    old_guard=next(n for n in old.body if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='TYPE_CHECKING')
    new_guard=next(n for n in new.body if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='TYPE_CHECKING')
    old_import=next((n for n in old_guard.body if isinstance(n,ast.ImportFrom) and n.module=='collections.abc'),None)
    new_import=next(n for n in new_guard.body if isinstance(n,ast.ImportFrom) and n.module=='collections.abc')
    if old_import is None:
        assert [a.name for a in new_import.names]==['Mapping'];new_guard.body.remove(new_import)
    elif not any(a.name=='Mapping' for a in old_import.names):
        assert [a.name for a in new_import.names]==[a.name for a in old_import.names]+['Mapping']
        new_import.names=[a for a in new_import.names if a.name!='Mapping']
class UndoJournalLookup(ast.NodeTransformer):
    def visit_Subscript(self,node: ast.Subscript) -> ast.Subscript:
        self.generic_visit(node)
        if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='_journal_actor_operations':
            assert not node.value.args and not node.value.keywords
            node.value=ast.Name(id='_SYSTEM_ACTOR_OPERATIONS',ctx=ast.Load())
        return node
class UndoIssuerName(ast.NodeTransformer):
    def visit_Name(self,node: ast.Name) -> ast.Name:
        if node.id=='issuer':node.id='_ACTOR'
        return node
def function_source(raw: bytes,node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> bytes:
    return b''.join(raw.splitlines(True)[node.lineno-1:node.end_lineno])
records={}
for label,variant in meta['variants'].items():
    assert static[label]['mypy']['exit']==0 and all(c['exit']==0 for c in static[label]['checks'])
    changes={};held={};tables={}
    for path,row in variant['files'].items():
        oldraw=(OUT/label/'before'/path).read_bytes();newraw=(OUT/label/'source'/path).read_bytes()
        old=ast.parse(oldraw);new=ast.parse(newraw);inverse=copy.deepcopy(new)
        if path.endswith('risk/native_paper.py'):
            helper=fn(inverse,'_journal_actor_operations')
            assert [n.value for n in ast.walk(helper) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('_NATIVE_')]==['_NATIVE_PAPER_JOURNAL_ISSUER']
            assert not any(isinstance(n,ast.Raise) for n in ast.walk(helper))
            assert all(ast.unparse(n) in {'module is not None','issuer is None'} for n in ast.walk(helper) if isinstance(n,ast.Compare))
            inverse.body[inverse.body.index(helper)]=copy.deepcopy(by_name(old,'_SYSTEM_ACTOR_OPERATIONS'))
            UndoJournalLookup().visit(inverse)
            issuer=cls(inverse,'_NativePaperJournalIssuer');oldissuer=cls(old,'_NativePaperJournalIssuer')
            field=next(n for n in issuer.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='operations')
            oldfield=next(n for n in oldissuer.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='operations')
            assert ast.unparse(field.annotation)=='Mapping[str, FunctionType]';field.annotation=copy.deepcopy(oldfield.annotation)
            completion=fn(inverse,'_complete_native_paper_journal_issuer');oldcompletion=fn(old,'_complete_native_paper_journal_issuer')
            returned=completion.body[-1];assert isinstance(returned,ast.Return) and isinstance(returned.value,ast.Call)
            wrapped=returned.value.args[1];assert isinstance(wrapped,ast.Call) and ast.unparse(wrapped.func)=='MappingProxyType'
            returned.value.args[1]=wrapped.args[0]
            update=next(n for n in oldcompletion.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=='_SYSTEM_ACTOR_OPERATIONS.update')
            completion.body.insert(-1,copy.deepcopy(update))
            deleted=next(n for n in old.body if isinstance(n,ast.Delete) and ast.unparse(n.targets[0])=='_make_system_execution_originals')
            inverse.body.append(copy.deepcopy(deleted))
            names=next(n for n in oldcompletion.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='names')
            tables['journal_names']=list(ast.literal_eval(names.value))
            allowed={'_system_actor_operation','_NativePaperJournalIssuer','_complete_native_paper_journal_issuer','_issue_native_paper_journal','_check_native_paper_journal'}
        elif path.endswith('risk/paper_protection.py'):
            helper=fn(inverse,'_protection_actor_issuer')
            assert not any(isinstance(n,ast.Raise) for n in ast.walk(helper))
            assert all(ast.unparse(n)=='module is not None' for n in ast.walk(helper) if isinstance(n,ast.Compare))
            inverse.body[inverse.body.index(helper)]=copy.deepcopy(by_name(old,'_ACTOR'))
            issuer=cls(inverse,'_ProtectionIssuer');oldissuer=cls(old,'_ProtectionIssuer')
            field=next(n for n in issuer.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='operations')
            field.annotation=copy.deepcopy(next(n.annotation for n in oldissuer.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='operations'))
            completion=fn(inverse,'complete_protection_actor');oldcompletion=fn(old,'complete_protection_actor')
            returned=completion.body[-1];assert isinstance(returned,ast.Return) and isinstance(returned.value,ast.Call)
            wrapped=returned.value.args[1];assert isinstance(wrapped,ast.Call) and ast.unparse(wrapped.func)=='MappingProxyType'
            returned.value.args[1]=wrapped.args[0]
            completion.body=[copy.deepcopy(oldcompletion.body[0]),*completion.body[:-1],ast.Assign(targets=[ast.Name(id='_ACTOR',ctx=ast.Store())],value=returned.value),copy.deepcopy(oldcompletion.body[-1])]
            for name in ['protection_actor_operation','protection_data_operation']:
                function=fn(inverse,name)
                assignments=[n for n in function.body if isinstance(n,ast.Assign) and ast.unparse(n.value)=='_protection_actor_issuer()']
                assert len(assignments)==1
                function.body.remove(assignments[0]);UndoIssuerName().visit(function)
            names=next(n for n in oldcompletion.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='names')
            tables['protection_names']=list(ast.literal_eval(names.value))
            allowed={'_ProtectionIssuer','complete_protection_actor','protection_actor_operation','protection_data_operation'}
        elif path.endswith('paper_financial_source.py'):
            funding=next(n for n in inverse.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_FUNDING' for t in n.targets))
            assert ast.unparse(funding.value)=='_OWNER_METHODS';funding.value=ast.Call(func=ast.Name(id='dict',ctx=ast.Load()),args=[ast.Name(id='_OWNER_METHODS',ctx=ast.Load())],keywords=[])
            function=fn(inverse,'_economic_actor');oldfunction=fn(old,'_economic_actor')
            assert ast.unparse(function.returns)=='tuple[_ActorOwner, ExecEngine, Mapping[str, FunctionType]]';function.returns=copy.deepcopy(oldfunction.returns)
            casts=[n for n in ast.walk(function) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='cast' and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='tuple[_ActorOwner, ExecEngine, Mapping[str, FunctionType]]']
            assert len(casts)==1;casts[0].args[0].value='tuple[_ActorOwner, ExecEngine, dict[str, FunctionType]]'
            allowed={'_economic_actor'}
        else:
            function=fn(inverse,'actor_operations');oldfunction=fn(old,'actor_operations')
            assert ast.unparse(function.returns)=='tuple[object, ExecEngine, Mapping[str, FunctionType]] | None';function.returns=copy.deepcopy(oldfunction.returns)
            allowed={'actor_operations'}
        restore_imports(old,inverse)
        assert DUMP(old)==DUMP(inverse),path
        newdefs: dict[str,list[ast.FunctionDef|ast.AsyncFunctionDef|ast.ClassDef]]={}
        for definition in new.body:
            if isinstance(definition,ast.FunctionDef|ast.AsyncFunctionDef|ast.ClassDef):
                newdefs.setdefault(definition.name,[]).append(definition)
        held[path]=[]
        for node in old.body:
            if isinstance(node,ast.FunctionDef|ast.AsyncFunctionDef|ast.ClassDef) and node.name not in allowed:
                assert function_source(oldraw,node)==function_source(newraw,newdefs[node.name].pop(0)),(path,node.name)
                held[path].append(node.name)
        changes[path]={'whole_module_exact_AST_inverse':True,'only_changed_definition_headers_or_lookups':sorted(allowed),'before_sha256':SHA(oldraw),'after_sha256':SHA(newraw)}
    records[label]={'head':variant['head'],'files':changes,'all_other_definitions_byte_held':held,'ordinary_operation_names_unchanged':tables,'journal_callbacks_count':len(tables['journal_names']),'protection_callbacks_count':len(tables['protection_names']),'existing_Sys_module_EOF_assignments_untouched':['paper_order_records._NATIVE_PAPER_JOURNAL_ISSUER','paper_protection_records._NATIVE_PAPER_PROTECTION_ISSUER'],'actual_task_owner_system_capture_functions_untouched':True,'absence_semantics':'Before complete Sys composition, journal table remains empty so same KeyError/direct-path or original InvalidCommit/system wrapper; protection None returns same route-none/unavailable. Once composed, read same existing object operations. No authority from this lookup.','no_added_Any_cast_typechecks_census_origin_credential_IO_or_clock':True,'new_sys_layer_import_edges':False,'FUNDING':'Existing MappingProxyType literal table aliased directly; two actual uses refresh/capture are reads only; no semantic calculation change','unnecessary_Delete':'Only private factory-name delete removed; factory and returned actual-execution closures byte-held. Token argument remains ignored compatibility DATA as before, no fence restored.'}
failure_path=REPO/'.cache/integration/p6-phase-join-01a20b61/4c-terminal-inspection-v1/FAILURES-BY-MODULE.json'
failure=json.loads(failure_path.read_bytes());matches=[]
for module,items in failure.items():
    for item in items:
        if any('HYG-' in str(line) for line in item.get('lines',[])):
            matches.append({'module':module,**item})
assert matches
context_path=REPO/'.cache/integration/p6-risk-config-cycle-context-01a20b61/tracked-adoption-v1/HYG-UNTOUCHED-SUBJECT-CONTEXT.json'
assert SHA(context_path.read_bytes())=='3a3194a7e4c888801101796305723758b2bbf78ca613d4220ce08a06a1184fa6'
record={'status':'CACHE_READONLY_DISPATCH_FUNDING_DELETE_CONTRACT_INVERSES_AND_STATIC_GREEN_RUNTIME_UNRUN','variants':records,'first_actual_4c_HYG_failure':matches,'unchanged_subject_context_sha256':SHA(context_path.read_bytes()),'static_sha256':SHA((OUT/'STATIC-v1.json').read_bytes()),'Root_and_P5_source_context_differences_preserved':'Rootnative/financial differ from currentP5; each has its own contextual hunk and wholemodule inverse, no fullfile donor replacement','no_trackedwrites_sourcelease_runtime_Docker_native_SSH':True,'owner_question_before_adoption':'P5 explicit release of these precise dispatch/type-only/FUNDING/Delete hunks required; existing class dispatch is ordinary current role routing, not a new grant. Composition availability must be checked with healthy actual Linux constructor/Task/loan tests before acceptance.','proposed_Linux_controls':['Current architecture HYG subject scan after combinedadoption, no waiver','Existing genuine manual P4 SYSTEM setting full/outcome chain tests exercise journal callbacks and actual Task/lease ownership','Existing actual protection SYSTEM TX1/TX2/O2 retained-stage/Writer/FULL tests exercise protection table without counterfeit actor DATA','Existing primary receiver/loan and actual clock resource lifetime controls from child packets; keep real foreign-source/task/duplicate-loan refusals','Original currentP5 Storeperformance controls remain its owner; no replay or borrowed acceptance']}
(OUT/'PROOF.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'proof_sha256':SHA((OUT/'PROOF.json').read_bytes()),'variants':list(records),'callbacks':{k:[v['journal_callbacks_count'],v['protection_callbacks_count']] for k,v in records.items()},'runtime':'UNRUN'}))
