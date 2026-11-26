"""Fixed current-role context over retained reviewed namespace-only mechanics."""
import ast
import copy
import hashlib
import json
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).parent
O=A/'installed-role-2b9-namespace-only'
R4=A/'bbf8-restored-namespace-static-r4/prospective-restored-r4-output/native-program.py.txt'
FACTS=A/'installed-role-2b9-readonly/public-facts.json'
READ=A/'installed-role-2b9-readonly/native-reader.py'
HEAD='d13450912708bf717db7c271deeaf466a20f0134'
RUN='DIAG-P6-SBOX-ROLE-D134-TEST-20261126--role-2b9cad1166fe96461bf8eac1cc86a6da'


def dump(node): return ast.dump(node,include_attributes=False)
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def write(name,value):
    with (O/name).open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n')


def main():
    assert not O.exists(),'Distinct prospective context already exists'
    O.mkdir()
    assert sha(FACTS)=='5f3d217e7c195bc060c960891edf1aab54d94f02025afe15646891401c275a31'
    facts=json.loads(FACTS.read_bytes())
    assert facts['run']==RUN and facts['source_head']==HEAD
    assert facts['staging_dev']==19 and facts['staging_ino']==23074765
    assert facts['case_owner_before']==facts['case_owner_after']=={'7803':{'pid':7803,'state':'ABSENT_AT_READ'}}
    assert not facts['case_or_actor_processes'] and not facts['unobserved_processes']
    assert facts['observer_ancestry_before']==facts['observer_ancestry_after']
    assert all(row=={'state':'ABSENT'} for row in facts['prefix_metadata'].values())
    assert tuple(facts['data_metadata']['stat'][:5])==(66304,22549396,16872,1000,1000)
    old_tree=ast.parse(R4.read_bytes())
    row=next(n for n in old_tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SOURCES' for t in n.targets))
    retained=ast.literal_eval(row.value)
    sources={key:retained[key] for key in ('namespace','coordinator','geometry','runner')}
    context={'RUN':RUN,'HEAD':HEAD,'DEV':19,'INO':23074765,'OWNER_PID':7803,'OWNER_BIRTH':39865477}
    tree=ast.parse(sources['coordinator'])
    changes=[]
    for n in tree.body:
        if isinstance(n,ast.Assign):
            names=[x.id for target in n.targets for x in ast.walk(target) if isinstance(x,ast.Name)]
            if names and all(name in context for name in names):
                changes.append((n,copy.deepcopy(n.value)))
                n.value=ast.Constant(context[names[0]]) if len(names)==1 else ast.Tuple(elts=[ast.Constant(context[name]) for name in names],ctx=ast.Load())
    sources['coordinator']=ast.unparse(ast.fix_missing_locations(tree))
    for node,old in changes: node.value=old
    assert dump(tree)==dump(ast.parse(retained['coordinator']))
    # Reuse the actually executed public reader definitions, excluding only its entry point.
    probe=ast.parse(READ.read_bytes())
    probe.body=[n for n in probe.body if not (isinstance(n,ast.FunctionDef) and n.name=='observe') and not (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='result' for t in n.targets)) and not isinstance(n,ast.Expr)]
    sources['probe']=ast.unparse(probe)+'\nPROCESS_LIMIT=4096\nACTOR_UIDS=frozenset({0,1000,1010})\n'
    sources['resources']='''"""Fixed installed-role context only; no prefix or DATA effects."""
from __future__ import annotations
import os
from typing import Any

def observe(owner: Any, geometry: Any) -> dict[str,Any]:
    owner.fast()
    expected=owner.expected['role_context']
    probe=owner.probe
    absent={}
    for path in expected['prefix_metadata']:
        owner.fast()
        actual=probe.stat_leaf(path)
        probe.require(actual=={'state':'ABSENT'},'CURRENT_ROLE_PREFIX_NOT_ABSENT')
        absent[path]=actual
    data=probe.identity(os.fstat(owner.parents['/data']))
    named=probe.identity(os.stat('data',dir_fd=owner.parents['/'],follow_symlinks=False))
    probe.require(data==named==tuple(expected['data_metadata']['stat']),'CURRENT_ROLE_READONLY_DATA_CHANGED')
    lock=probe.runner_lock()
    probe.require(lock==expected['lock_record_metadata'],'CURRENT_ROLE_LOCK_RECORD_CHANGED')
    if not owner.namespace_removed:
        for name,prior in expected['records'].items():
            owner.fast()
            actual=probe.read_record(owner.base,name,frozenset(prior['public']),uid=0)
            probe.require(actual['public']==prior['public'] and actual['sha256']==prior['sha256'] and tuple(actual['stat'])==tuple(prior['stat']),'CURRENT_ROLE_ORIGINAL_RECORD_CHANGED')
    owner.fast()
    return {'prefixes_absent':absent,'DATA_readonly_metadata':list(data),'lock_record_unchanged':True,'DATA_not_owned_or_restored':True,'original_role_births_verified_before_namespace_deletion':not owner.namespace_removed}
'''
    # The original runner's core argument is stored but never read: no Core15 code is loaded.
    assert 'core.' not in sources['runner']
    cls=next(n for n in ast.parse(sources['coordinator']).body if isinstance(n,ast.ClassDef) and n.name=='FixedDisposition')
    assert not any(isinstance(n,ast.Attribute) and isinstance(n.value,ast.Attribute) and n.value.attr=='core' for n in ast.walk(cls))
    expected={'run':RUN,'dev':19,'ino':23074765,'source_head':HEAD,'target':'test','native_boot_id':facts['boot_id'],'native_namespaces':facts['namespaces'],'public_records':{'uncertainty':facts['records']['uncertainty.json']},'role_context':facts}
    # Documentation-only serialization, with exact inverse for every executable AST.
    minifier_path=A/'bbf8-restored-namespace-static-r4/recover_bbf8_restored_namespace_r4_candidate.py'
    helper=next(n for n in ast.parse(minifier_path.read_bytes()).body if isinstance(n,ast.FunctionDef) and n.name=='minify_documentation')
    namespace={'ast':ast,'copy':copy,'hashlib':hashlib,'Any':object}
    exec(compile(ast.Module(body=[helper],type_ignores=[]),'<retained-documentation-serializer>','exec'),namespace)
    docs={}
    for key,value in sources.items():
        sources[key],docs[key]=namespace['minify_documentation'](value)
        ast.parse(sources[key])
    write('SOURCES.json',sources)
    write('EXPECTED.json',expected)
    write('CONTEXT-PROOF.json',{'scope':'ONE_CURRENT_2B9_NAMESPACE_ONLY_NOT_NATIVE_OR_PHASE_SUCCESS','input_R4_program_sha256':sha(R4),'actual_current_facts_path':str(FACTS),'actual_current_facts_sha256':sha(FACTS),'actual_reader_source_sha256':sha(READ),'context':context,'coordinator_AST_exact_after_restoring_only_context_literals':True,'retained_whole_namespace_runner_geometry_AST_exact_before_documentation_serialization':True,'core_constructor_slot':'None; original unused stored parameter only; no Core15 resource module loaded','new_context_module':'resources: seven absences, current DATA/lock preservation and original six birth records before namespace effects only','all_deletion_fsync_debt_preparation_marker_last_deadlines':'retained original V4/AC2 bodies','source_sha256':{key:hashlib.sha256(value.encode()).hexdigest() for key,value in sources.items()},'documentation_only_inverse':docs,'operation_plan':['fresh exact-source/tool identities and same-call W admission','open held original ancestor/staging/real flock FDs and verify current birth/boot/owner/case actors','verify original six birth records and seven current absences; DATA readonly baseline only','fresh namespace full9 capture; settle all prior empty-directory/root durability debt within original30s','repeat marker/context/full9/prepared seals then original final2s removal','original kernel guard; marker last; root fsync; same namespace rmdir; parent fsync','observe actual namespace absence and unchanged seven absences/DATA/lock; close all FDs preserving primary'],'no_fake_census_or_case_success':True})
    print(json.dumps({'output':str(O),'sources':len(sources),'namespace_sha256':hashlib.sha256(sources['namespace'].encode()).hexdigest(),'context_proof_sha256':sha(O/'CONTEXT-PROOF.json')}))


if __name__=='__main__': main()
