from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-public-core-healthz'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'public-healthz-author-v1/h5-actual-arch2-repair-v1'
security=(W/'src/trader_dash/security.py').read_bytes(); tests=(W/'tests/architecture/test_tripwires.py').read_bytes()
source_tree=ast.parse(security.decode('utf-8')); test_tree=ast.parse(tests.decode('utf-8'))
statements=[ast.dump(n) for n in ast.walk(source_tree) if isinstance(n,ast.stmt)]
names={'_assert_portal_health_delegates','_assert_portal_health_authentic','_assert_portal_health_origin_path'}
matches=[]
for fn in test_tree.body:
    if not isinstance(fn,ast.FunctionDef) or fn.name not in names:continue
    literals=[]
    for call in ast.walk(fn):
        if isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='_portal_core_statements' and len(call.args)>1 and isinstance(call.args[1],ast.Constant) and type(call.args[1].value)is str:
            literals.append(call.args[1].value)
    if fn.name=='_assert_portal_health_origin_path':
        assignment=next(n for n in fn.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='expected' for t in n.targets))
        literals.append(ast.literal_eval(assignment.value))
    for literal in literals:
        parsed=ast.parse(literal).body
        assert len(parsed)==1
        count=statements.count(ast.dump(parsed[0]))
        assert count==1,(fn.name,literal,count)
        matches.append({'predicate_function':fn.name,'literal_sha256':hashlib.sha256(literal.encode('utf-8')).hexdigest(),'actual_AST_statement_matches':count})
source_defs={n.name:n for n in source_tree.body if isinstance(n,ast.FunctionDef)}
scope=source_defs['_health_scope']
locals_by_name={n.name:n for n in scope.body if isinstance(n,ast.FunctionDef)}
predicate=next(n for n in test_tree.body if isinstance(n,ast.FunctionDef) and n.name=='_assert_portal_health_delegates')
for name,local in [('expected_current','current'),('expected_hold','hold')]:
    assignment=next(n for n in predicate.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets))
    # ast.parse(...).body, with a literal argument; no predicate/test execution.
    assert isinstance(assignment.value,ast.Attribute) and isinstance(assignment.value.value,ast.Call)
    text=ast.literal_eval(assignment.value.value.args[0])
    assert [ast.dump(n) for n in ast.parse(text).body]==[ast.dump(n) for n in locals_by_name[local].body]
out=E/'LITERAL_PREDICATE_AST_QUALIFICATION.json'; assert not out.exists()
data={'status':'LITERAL_PARSE_AND_SOURCE_AST_MATCH_ONLY_NOT_GUARD_CALLBACK_NOT_PYTEST','security_sha256':hashlib.sha256(security).hexdigest(),'architecture_sha256':hashlib.sha256(tests).hexdigest(),'literal_matches':matches,'critical_local_current_hold_AST_exact':True,'no_product_or_test_import_execution':True}
out.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8');print(json.dumps({'path':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'literal_statements':len(matches)},indent=2))
