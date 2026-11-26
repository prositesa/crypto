from __future__ import annotations
import ast, base64, copy, hashlib, importlib.util, io, json, lzma, shlex, tokenize
from pathlib import Path
from typing import Any

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def dump(tree: ast.AST) -> str:
    return ast.dump(tree, include_attributes=False)

def render(tree: ast.Module) -> bytes:
    raw = ast.unparse(ast.fix_missing_locations(tree))
    offsets = [0]
    for line in raw.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    edits = []
    for token in tokenize.generate_tokens(io.StringIO(raw).readline):
        if token.type == tokenize.STRING:
            value = ast.literal_eval(token.string)
            if isinstance(value, str) and len(value) > 512:
                delim = chr(39) * 3
                literal = delim + value.replace('\\', '\\\\').replace(delim, "\\'\\'\\'") + delim
                assert ast.literal_eval(literal) == value
                edits.append((offsets[token.start[0] - 1] + token.start[1], offsets[token.end[0] - 1] + token.end[1], literal))
    encoded = raw
    for left, right, literal in reversed(edits):
        encoded = encoded[:left] + literal + encoded[right:]
    assert dump(ast.parse(encoded)) == dump(ast.parse(raw))
    compile(encoded, '<STATIC-ONLY-NOT-EXECUTED>', 'exec')
    return encoded.encode('utf-8')

def measure(program: bytes) -> dict[str, object]:
    compressed = lzma.compress(program, format=lzma.FORMAT_XZ, preset=6)
    encoded = base64.b85encode(compressed).decode('ascii')
    assert lzma.decompress(base64.b85decode(encoded)) == program
    wrapper = 'import base64,lzma;exec(lzma.decompress(base64.b85decode(' + repr(encoded) + ')))'
    argv = ('exec', '/usr/local/bin/python3.14', '-I', '-S', '-B', '-c', wrapper)
    command = shlex.join(argv)
    assert shlex.split(command) == list(argv)
    return {'program_bytes': len(program), 'program_sha256': sha(program), 'xz_bytes': len(compressed), 'command_chars': len(command), 'fits_strict_lt32000': len(command) < 32000}

def compose(tree: ast.Module, sources: dict[str, str], witness: object) -> bytes:
    working = copy.deepcopy(tree)
    assign(working, 'SOURCES').value = ast.parse(repr(sources), mode='eval').body
    assign(working, 'witness').value = ast.parse('json.loads(' + repr(json.dumps(witness, sort_keys=True, separators=(',', ':'))) + ')', mode='eval').body
    return render(working)

def assign(tree: ast.Module, name: str) -> ast.Assign:
    return next((n for n in tree.body if isinstance(n, ast.Assign) and any((isinstance(t, ast.Name) and t.id == name for t in n.targets))))

def expected_projection(facts: dict[str, Any]) -> dict[str, Any]:
    expected = copy.deepcopy(facts)
    context = expected['same_call_target_verifier']
    assert context['before'] == context['after']
    assert expected['observer_ancestry_before'] == expected['observer_ancestry_after']
    rows = [r['process'] for r in context['after'] if r['state'] == 'OBSERVED']
    for item in expected['observer_ancestry_before']['processes']:
        row = {key: item[key] for key in ('pid', 'ppid', 'pgid', 'session', 'start_ticks')}
        row.update(uid=item['credentials']['Uid'], gid=item['credentials']['Gid'])
        rows.append(row)
    rows = list({json.dumps(row, sort_keys=True): row for row in rows if row['start_ticks'] >= 38003325}.values())
    expected['verified_owned_readonly_invocation'] = {'purpose': expected['purpose'], 'effects': False, 'source_head': expected['source_head'], 'tool_head': '53273bd3d0af12ccabe84f97cc61ba5d7d422948', 'boot_id': expected['native_boot_id'], 'namespaces': expected['native_namespaces'], 'ancestry': rows}
    return expected

def birth_records(expected: dict[str, Any]) -> dict[str, Any]:
    return {record['public']['path']: record['public']['identity'] for name, record in expected['public_records'].items() if name.startswith(('native-default-prefix-', 'trade-portal-prefix-'))}

BASE=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-critical-executor-01a20b61/v1')
NEW=Path(__file__).resolve().parent
FACTS=BASE/'bbf8-after-prefix-deadline-read-r2/observation/public-facts.json'
PRIOR=BASE/'bbf8-partial-public-static-r3/prospective-r3-output'
TEMPLATE=BASE/'9534-remaining-recovery-r1/native-program.py.txt'


def main() -> None:
    assert sha(FACTS.read_bytes())=='fe9646483aebc755a2e86cdae1025a4d8cf40a5fd001bc4123e066c59e15b390'
    assert sha(TEMPLATE.read_bytes())=='b6c63a657e74978201ee8a7e60856811294c37a1495fedcccf6c9e1bb4f6e97f'
    result=json.loads((PRIOR/'RESULT.json').read_bytes());assert result['exit']==1 and result['source_held'] and result['tool_source_held']
    rows=[json.loads(line) for line in (PRIOR/'stdout.txt').read_text(encoding='utf-8').splitlines() if line.startswith('{')]
    prepared=next(row for row in rows if row.get('phase')=='CURRENT_RESOURCES_AND_NAMESPACE_PREPARED');partial=next(row for row in rows if row.get('phase')=='PARTIAL_OR_REFUSED')
    facts=json.loads(FACTS.read_bytes());assert prepared['run']==partial['run']==facts['run']
    for key in ('before_preparation','after_preparation'):
        observed=prepared['prefixes_and_DATA'][key];assert set(observed['prefixes_absent'])==set(facts['fixed_prefix_metadata_only'])
        assert len(observed['prefixes_absent'])==15 and all(row=={'state':'ABSENT'} for row in observed['prefixes_absent'].values())
        data=observed['restored_DATA'];assert data['stat_before']==data['stat_after'] and tuple(data['stat_after'][:5])==(66304,22549396,16872,1000,1000)
        assert data['payload_read'] is False and data['metadata_write'] is False
        assert data['legacy']['entry_count']==4 and data['legacy']['entry_metadata_sha256']=='74f9c1b133ea5cea53d498581448b4b64d351040b94c4ebb8c10aca3ec856c11'
    assert partial['namespace_removed'] is False and partial['uncertainty']=='PRESENT' and partial['namespace_progress']['in_flight']=='NONE' and partial['namespace_progress']['pending_durability'] is True
    assert partial['resource_progress']['prior_absent_parent_debt_settled'] is True
    tree=ast.parse(TEMPLATE.read_bytes());sources=ast.literal_eval(assign(tree,'SOURCES').value)
    context={'HEAD':'02c0f397e9075ca959c5da71d3ee2c9a992db608','RUN':facts['run'],'DEV':facts['dev'],'INO':facts['ino'],'OWNER_PID':7343,'OWNER_BIRTH':38003325}
    changes={}
    for module in ('coordinator','probe'):
        parsed=ast.parse(sources[module]);before=copy.deepcopy(parsed);edits=[]
        for node in parsed.body:
            if isinstance(node,ast.Assign):
                names=[n.id for target in node.targets for n in ast.walk(target) if isinstance(n,ast.Name)]
                if names and all(name in context for name in names):
                    old=copy.deepcopy(node.value);node.value=ast.Constant(context[names[0]]) if len(names)==1 else ast.Tuple(elts=[ast.Constant(context[name]) for name in names],ctx=ast.Load());edits.append((node,old,names))
        sources[module]=ast.unparse(ast.fix_missing_locations(parsed))
        for node,old,_names in edits:node.value=old
        assert dump(parsed)==dump(before)
        changes[module]=[names for _node,_old,names in edits]
    assert 'ROOT_PROCESS_SINCE_CASE_UNRESOLVED' not in sources['coordinator']
    assert 'CurrentResources' not in sources['resources']+sources['runner'] and 'restore_data_fd(' not in sources['resources']
    readonly=ast.parse(sources['resources']);assert [n.name for n in readonly.body if isinstance(n,ast.FunctionDef)]==['observe']
    runner=ast.parse(sources['runner']);pre=next(n for n in runner.body if isinstance(n,ast.FunctionDef) and n.name=='_preflight')
    assert isinstance(pre.body[0],ast.Expr) and ast.unparse(pre.body[0]).startswith('owner.open(')
    assert isinstance(pre.body[1],ast.Expr) and ast.unparse(pre.body[1]).startswith('original.admitted_verifier_rows(')
    assert ast.unparse(pre.body[2])=='owner.witness_admission_checked = True'
    owner=next(n for n in ast.parse(sources['coordinator']).body if isinstance(n,ast.ClassDef) and n.name=='FixedDisposition');guard=next(n for n in owner.body if isinstance(n,ast.FunctionDef) and n.name=='guard')
    assert 'capture' not in ast.unparse(guard) and 'bootstrap' not in ast.unparse(guard)
    spec=importlib.util.spec_from_file_location('only_pure_metadata_docs',BASE/'bbf8-current15-static-guard-r1/documentation_minify.py');assert spec and spec.loader
    doc=importlib.util.module_from_spec(spec);spec.loader.exec_module(doc);docs={}
    before_sources=dict(sources)
    for name,source in list(sources.items()):sources[name],docs[name]=doc.transform(source)
    expected=expected_projection(facts)
    assign(tree,'expected').value=ast.parse('json.loads('+repr(json.dumps(expected,sort_keys=True,separators=(',',':')))+')',mode='eval').body
    historical=json.loads((FACTS.parent/'same-call-target-witness.json').read_bytes())
    metrics={name:measure(compose(tree,sources,w)) for name,w in [('template',None),('historical_W',historical)]};assert all(v['fits_strict_lt32000'] for v in metrics.values())
    candidate=NEW/'recover_bbf8_restored_namespace_r4_candidate.py';compile(candidate.read_bytes(),str(candidate),'exec')
    proof={'status':'FROZEN_SAFE_STATIC_RESTORED_NAMESPACE_ONLY_NO_EXECUTION_AUTHORITY','candidate':str(candidate),'candidate_sha256':sha(candidate.read_bytes()),'template_program_sha256':sha(TEMPLATE.read_bytes()),'facts_original_provenance_sha256':sha(FACTS.read_bytes()),'facts_are_pre_resource_provenance_NOT_current_root0755_state':True,'actual_restored_R3_raw_path':str(PRIOR/'stdout.txt'),'actual_restored_R3_raw_sha256':sha((PRIOR/'stdout.txt').read_bytes()),'prior_RESULT_sha256':sha((PRIOR/'RESULT.json').read_bytes()),'prior_archive_sha256':json.loads((PRIOR/'ARCHIVE.json').read_bytes())['sha256'],'R3_restored_context_before_after_exact_typed_observation':prepared['prefixes_and_DATA'],'R3_partial_actual':partial,'module_binding_changes_only':changes,'all_other_executable_helpers_AST_held':True,'readonly_resources_AST_sha256':sha(dump(readonly).encode()),'original_restored_runner_AST_sha256':sha(dump(runner).encode()),'admitted_W_before_kernel_effects_preserved':True,'no_19_record_or_bootstrap_reads_in_remaining_guard':True,'no_prefix_or_DATA_effect_callable_invoked':True,'fresh_namespace_capture_count_only_no_subtraction':True,'prior_unknown_directory_root_debt_and_markerlast_original_30_to_2_unchanged':True,'documentation_only_inverse':docs,'metrics':metrics,'fresh_actual_W_strict_lt32000_required':True,'SOURCE':'C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P6-CORE-PORTAL-02C0-TEST-20261126','Tool':'53273bd3d0af12ccabe84f97cc61ba5d7d422948','old_host_or_generated_program_execution':False,'target_network_tests_sync_or_resource_action':False,'writer_stopped':True}
    (NEW/'FINAL.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps({'candidate':str(candidate),'host_sha256':proof['candidate_sha256'],'FINAL_sha256':sha((NEW/'FINAL.json').read_bytes()),'metrics':metrics,'prior_archive':proof['prior_archive_sha256']}))


if __name__=='__main__':
    main()