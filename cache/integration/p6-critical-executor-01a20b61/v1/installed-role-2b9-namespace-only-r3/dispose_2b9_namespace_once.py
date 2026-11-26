"""ONE current installed-role namespace disposition; all resource paths remain absent."""
import ast
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
A=Path(__file__).parent
OUT=A/'one-output'
SOURCE=C/'.cache/integration/frozen/DIAG-P6-SBOX-ROLE-D134-TEST-20261126'
HEAD='d13450912708bf717db7c271deeaf466a20f0134'
LABEL='RECOVER-P6-SBOX-ROLE-D134-2B9-NAMESPACE-R3-20261126'
PROOF_SHA='71b0d605130a8885b8b2d2e5a093c4362ada1bd2b2c7cc248fb978e3b078f275'


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    return module


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,value):
    with path.open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,indent=2,sort_keys=True);stream.write('\n')


def inputs():
    assert sha(A/'CONTEXT-PROOF.json')==PROOF_SHA
    proof=json.loads((A/'CONTEXT-PROOF.json').read_bytes())
    for path,pin in proof['prior_file_pins'].items():
        assert sha(Path(path))==pin,'Prior actual controlled partial changed'
    sources=json.loads((A/'SOURCES.json').read_bytes())
    assert {key:hashlib.sha256(value.encode()).hexdigest() for key,value in sources.items()}==proof['source_sha256']
    assert sha(Path(proof['actual_current_facts_path']))==proof['actual_current_facts_sha256']
    expected=json.loads((A/'EXPECTED.json').read_bytes())
    assert expected['source_head']==HEAD and expected['target']=='test' and expected['dev']==19 and expected['ino']==23074765
    return sources,expected


def assemble(sources,expected,witness,contract):
    program='from __future__ import annotations\nimport sys,json,types\nSOURCES='+repr(sources)+'\nmodules={"core":None}\n'
    program+='for key,source in SOURCES.items():\n module=types.ModuleType("fixed_role_namespace_"+key)\n sys.modules[module.__name__]=module\n exec(compile(source,"<fixed-role-"+key+">","exec"),module.__dict__)\n modules[key]=module\n'
    for key,value in (('expected',expected),('witness',witness),('contract',contract)):
        program+=key+'=json.loads('+repr(json.dumps(value,sort_keys=True,separators=(',',':')))+')\n'
    program+='raise SystemExit(modules["runner"].run(modules,expected,witness,contract,'+repr(hashlib.sha256(sources['namespace'].encode()).hexdigest())+'))\n'
    ast.parse(program)
    return program.encode()


def main():
    sources,expected=inputs()
    transport=load(C/'.cache/integration/p6-core-portal-12ff-custody-01a20b61/v5-distinct-current-recovery/dispose_once.py','role_2b9_original_transport')
    binding,tool,contract=transport.bound_tool()
    template=assemble(sources,expected,None,contract)
    command,_=transport.transport(template,'/usr/local/bin/python3.14')
    if '--execute' not in sys.argv:
        print(json.dumps({'scope':'STATIC_BUILD_ONLY','template_chars':len(command),'limit':32000,'fresh_W_bound_still_required':True,'host_sha256':sha(Path(__file__)),'source_sha256':{key:hashlib.sha256(value.encode()).hexdigest() for key,value in sources.items()}}))
        return
    assert not OUT.exists(),'ONE already recorded; no automatic retry'
    OUT.mkdir()
    q=load(C/'_wf/claude-85437152/qualify.py','role_2b9_original_qualify')
    before=q.receipt.ident(SOURCE)
    tool_before=q.receipt.ident(tool)
    assert before['head']==HEAD and not before['status_porcelain']
    assert tool_before['head']==binding['TOOL_HEAD'] and not tool_before['status_porcelain']
    save(OUT/'source-before.json',before);save(OUT/'tool-before.json',tool_before)
    save(OUT/'ROOT-ONE.json',{'action':'ONE_DISTINCT_2B9_REMAINING_ONLY_AFTER_ACTUAL_CONTROLLED_R2_PARTIAL','authority':'Root explicit 2026-11-26 continuation under user whole-goal/AGENTS12; no extra human ACK','run':expected['run'],'staging_dev':19,'staging_ino':23074765,'source_head':HEAD,'host_sha256':sha(Path(__file__)),'context_proof_sha256':PROOF_SHA,'actual_public_facts_sha256':'5f3d217e7c195bc060c960891edf1aab54d94f02025afe15646891401c275a31','actual_public_read_archive_sha256':'83c1ac2b708aa752c567fd252e10aa5567537b2cfaba8b4caebbe3700363104e','original_failed_case_archive_sha256':'8cc105266eb68bcbb4c955cb8577c5ef46f2f5d57c9b9a4d4b8e16e8637f8656','prior_actual_controlled_partial_archive_sha256':'037275d1b0a4b382cea9c4e0eff99beca61b9ac127f4603abbe31661fe0d7997','prefix_and_DATA_effects':False,'original_resource30_namespace2_and_marker_last':True,'no_fake_namespace_census_or_case_success':True,'no_retry':True})
    gate=transport.load(tool/'scripts/linux_gate.py','role_2b9_actual_W_gate')
    link=gate.RouterLink.default('test')
    assert link.target.name=='test' and link.target.host=='root@172.31.0.3'
    code=3;native='NOT_STARTED'
    primary=None
    evidence_errors=[]
    try:
        witness=gate.check_target(link,OUT,process_witness=True)
        save(OUT/'same-call-target-witness.json',witness)
        program=assemble(sources,expected,witness,contract)
        command,codec=transport.transport(program,gate.ROUTER_PYTHON)
        (OUT/'native-program.py.txt').write_bytes(program)
        save(OUT/'command-metadata.json',{'chars':len(command),'limit':32000,'codec':codec,'program_sha256':hashlib.sha256(program).hexdigest()})
        native='REQUESTED_UNCONFIRMED'
        code,raw=link.remote(command,cwd=OUT,timeout_s=gate.QUICK_TIMEOUT_S,log=OUT/'native-disposition.log')
        native='RETURNED'
        (OUT/'stdout.txt').write_text(raw,encoding='utf-8',newline='\n')
        print(json.dumps({'exit':code,'stdout':str(OUT/'stdout.txt')}))
    except BaseException as error:
        primary=error
    finally:
        after=tool_after=None
        try:
            after=q.receipt.ident(SOURCE)
        except BaseException as error:
            evidence_errors.append(error)
        try:
            tool_after=q.receipt.ident(tool)
        except BaseException as error:
            evidence_errors.append(error)
        for name,value in (('source-after.json',after),('tool-after.json',tool_after)):
            try:
                save(OUT/name,value if value is not None else {'state':'UNOBSERVED_IDENTITY'})
            except BaseException as error:
                evidence_errors.append(error)
        try:
            save(OUT/'RESULT.json',{'decision_consumed':True,'exit':code,'native_invocation':native,'source_held':after is not None and q.receipt.unchanged(before,after),'tool_source_held':tool_after is not None and q.receipt.unchanged(tool_before,tool_after),'head':HEAD,'run':expected['run'],'initiating_error_type':type(primary).__name__ if primary is not None else None,'evidence_error_types':[type(error).__name__ for error in evidence_errors]})
        except BaseException as error:
            evidence_errors.append(error)
        try:
            archive,digest=q.archive_logs(OUT,SOURCE,LABEL)
        except BaseException as error:
            evidence_errors.append(error)
        else:
            try:
                save(OUT/'ARCHIVE.json',{'archive':str(archive),'sha256':digest})
            except BaseException as error:
                evidence_errors.append(error)
    if primary is not None:
        if evidence_errors:
            prior=primary.__cause__
            raise primary from BaseExceptionGroup('independent disposition evidence retirement',([prior] if prior is not None else [])+evidence_errors)
        raise primary
    if evidence_errors:
        if code!=0:
            raise RuntimeError(f'Original native disposition exit{code}; independent evidence failure') from BaseExceptionGroup('disposition evidence',evidence_errors)
        raise BaseExceptionGroup('disposition evidence',evidence_errors)
    raise SystemExit(code)


if __name__=='__main__': main()
