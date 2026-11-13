from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO');E=R/'.cache/claude-85437152/p5-primary-receiver/h5-cf02-fault-repair-v1'
old=R/'_wf/codex-01a187fc/run_primary_bounded_2584_20261113.py';raw=old.read_bytes();sha=lambda b:hashlib.sha256(b).hexdigest();assert sha(raw)=='c50fae5415ba25ca38d6413ff3de7d04f50d4415c46e47a238fb89d5faac71be'
src=raw.decode('utf-8');start=src.index("    if '[' in parts[-1]:\n");end=src.index("    assert name.startswith('tests/')",start);old_parse=src[start:end]
new_parse='''    if '[' in parts[-1]:
        if parts[-1] == 'test_run_row_is_killed_in_the_call_phase[NEW-E15-CF-02]':
            assert len(parts) == 2 and name == 'tests/hardening/h5/test_mutation_round.py'
            parts[-1], selected_parameter = 'test_run_row_is_killed_in_the_call_phase', 'NEW-E15-CF-02'
        else:
'''+''.join('    '+line if line.strip() else line for line in old_parse.splitlines(True)[1:])
src=src[:start]+new_parse+src[end:]
start=src.index('    if selected_parameter is not None:\n');end=src.index('for tree in seen.values():',start);old_check=src[start:end]
new_check='''    if selected_parameter == 'NEW-E15-CF-02':
        assert isinstance(node, ast.FunctionDef)
        expected_decorator = ast.parse('pytest.mark.parametrize("row", CATALOGUE.of_kind(Kind.RUN), ids=_row_id)', mode='eval').body
        assert len(node.decorator_list) == 1
        assert ast.dump(node.decorator_list[0], include_attributes=False) == ast.dump(expected_decorator, include_attributes=False)
        catalogue_name = 'tests/hardening/h5/rows/exec.json'
        catalogue_raw = (F / catalogue_name).read_bytes()
        assert sha(catalogue_raw) == before['files'][catalogue_name]['sha256']
        matches = [row for row in json.loads(catalogue_raw) if row.get('id') == selected_parameter]
        assert len(matches) == 1
        row = matches[0]
        assert row['kind'] == 'RUN' and row['module'] == 'trader.adapters.paper.venue'
        assert row['killing'] == ['tests/unit/paper/test_venue.py::test_live_envelope_or_live_scope_never_reaches_the_paper_core']
        target_name = 'src/trader/adapters/paper/venue.py'
        target_raw = (F / target_name).read_bytes()
        assert sha(target_raw) == before['files'][target_name]['sha256']
        target_source = target_raw.decode('utf-8')
        assert target_source.count(row['anchor']) == 1 and row['anchor'] != row['replacement']
        compile(target_source.replace(row['anchor'], row['replacement'], 1), '<source-only-original-CF02-payload-preflight>', 'exec')
        literal_parameter_inputs[selector] = {'parameter': 'row', 'selected_id': selected_parameter, 'catalogue_sha256': sha(catalogue_raw), 'source_sha256': sha(target_raw), 'row': row, 'decorator_AST_exact': True}
    elif selected_parameter is not None:
'''+''.join(old_check.splitlines(True)[1:])
src=src[:start]+new_check+src[end:]
assert src.replace(new_parse,old_parse,1).replace(new_check,old_check,1)==raw.decode('utf-8')
ast.parse(src);target=R/'_wf/codex-01a187fc/run_primary_cf02_bounded_2584_20261113.py';assert not target.exists();target.write_bytes(src.encode('utf-8'))
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/current-0ea-controls'
selector=B/'H5_CF02_SELECTOR.json';assert not selector.exists();selector.write_text(json.dumps(['tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[NEW-E15-CF-02]'],indent=2)+'\n',encoding='utf-8')
proof={'original_outer_sha256':sha(raw),'outer_sha256':sha(target.read_bytes()),'inverse_exact':True,'only_delta':'Exact original H5 CF02 parameter spelling plus original dynamic-catalogue AST/source/row proof; no other selector/gate/capture/receipt change','source':'0ea636689eaad8a26fc6a57eca8d7cab006243fe','selector_sha256':sha(selector.read_bytes()),'runtime':'UNRUN','scope':'One originally failed row; original baseline/mutant/final-baseline and strict call-phase verdict retained'}
(E/'ROOT_CALLER_REVIEW.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8');print(json.dumps(proof))
