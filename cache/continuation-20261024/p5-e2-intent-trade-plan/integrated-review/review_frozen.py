import ast, collections, hashlib, json, pathlib, re, datetime
root=pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-p5-e2-order-state')
cache=pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/p5-e2-intent-trade-plan')
out=cache/'integrated-review'
sha=lambda b:hashlib.sha256(b).hexdigest()
def source(rel):return (root/rel).read_bytes()
ready=json.loads((cache/'source-proof.json').read_text())
pins={p:{'expected':s,'actual':sha(source(p)),'match':sha(source(p))==s} for p,s in ready['owned6_sha256'].items()}
old=(cache/'before/src/trader_domain/exec_machine.py').read_bytes()
cur=(cache/'after/src/trader_domain/exec_machine.py').read_bytes()
def norm(node):return ast.dump(node, include_attributes=False)
def targetnames(node):
    if isinstance(node,ast.Name):return [node.id]
    if isinstance(node,(ast.Tuple,ast.List)):return [x for n in node.elts for x in targetnames(n)]
    return []
def bindings(data):
    rows=collections.defaultdict(list)
    for n in ast.parse(data).body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            rows[n.name].append(('definition',norm(n)))
        elif isinstance(n,ast.ImportFrom):
            for a in n.names:rows[a.asname or a.name].append(('from',n.level,n.module,a.name))
        elif isinstance(n,ast.Import):
            for a in n.names:rows[a.asname or a.name.split('.')[0]].append(('import',a.name,a.asname))
        elif isinstance(n,ast.Assign):
            for t in n.targets:
                for name in targetnames(t):rows[name].append(('assignment',norm(n)))
        elif isinstance(n,ast.AnnAssign):
            for name in targetnames(n.target):rows[name].append(('assignment',norm(n)))
        elif isinstance(n,ast.TypeAlias):
            rows[n.name.id].append(('typealias',norm(n)))
    return rows
b0,b1=bindings(old),bindings(cur)
diff={k:{'old':v,'new':b1.get(k)} for k,v in b0.items() if v!=b1.get(k)}
olddefs=[n for n in ast.parse(old).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
newdefs=collections.defaultdict(list)
for n in ast.parse(cur).body:
    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):newdefs[n.name].append(norm(n))
oldprops=(cache/'before/tests/unit/execution/test_oms_properties.py').read_bytes()
currentprops=source('tests/unit/execution/test_oms_properties.py')
docbefore=(cache/'runtime-doc-followup/EXECUTION.before.md').read_bytes()
docafter=(cache/'runtime-doc-followup/EXECUTION.proposed.md').read_bytes()
decode=lambda b:b.decode('utf-8-sig')
inline=lambda b:re.findall(r'`[^`\r\n]+`',decode(b))
historical=lambda b:[l for l in decode(b).splitlines() if 'NTFS' in l or 'FlushFileBuffers' in l]
oldbody=decode(docbefore).split('## Amendments 2026-10-09',1)[1]
newbody=decode(docafter).split('Source: `spec/readme-answers.md`',1)[1]
oldbody=oldbody.split('Source: `spec/readme-answers.md`',1)[1]
dependencies=['src/trader_domain/venue_models.py','src/trader_domain/exec_ids.py','src/trader_domain/risk_verdict.py','src/trader_domain/risk_intent.py','src/trader_domain/guard_wire.py','src/trader_domain/risk_inputs.py','src/trader_domain/contract_family.py','src/trader_domain/venues.py','src/trader_domain/user_events.py','src/trader_domain/exchange_models.py','src/trader_domain/outcomes.py','tests/unit/execution/test_order_table.py','tests/unit/execution/test_algo_table.py','tests/unit/risk/support.py']
proof={
 'schema':'E2-integrated-review-source-proof-v1',
 'reviewer':'Codex /root/e2_integrated_review',
 'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'scope':'OWN6 frozen source review; no product imports, tests, native, source/Git/docs changes',
 'source_ready_sha256':sha((cache/'source-ready.json').read_bytes()),
 'source_proof_sha256':sha((cache/'source-proof.json').read_bytes()),
 'owned6_pins':pins,
 'frozen_machine_pin':sha(cur),
 'baseline_machine_pin':sha(old),
 'namespace':{'old_top_level_binding_count':len(b0),'old_bindings_and_multiplicity_semantically_identical':not diff,'differences':diff,'new_names':sorted(set(b1)-set(b0)),'old_definition_count':len(olddefs),'old_definition_ast_identity':all(newdefs[n.name]==[norm(n)] for n in olddefs),'old_module_docstring_exact':ast.get_docstring(ast.parse(old))==ast.get_docstring(ast.parse(cur))},
 'old_properties':{'prefix_bytes':len(oldprops),'prefix_sha256':sha(oldprops),'byte_exact':currentprops[:len(oldprops)]==oldprops},
 'doc':{'before_sha256':sha(docbefore),'proposed_sha256':sha(docafter),'actual_sha256':sha(source('docs/EXECUTION.md')),'actual_matches_proposal':source('docs/EXECUTION.md')==docafter,'inline_code_sequence_exact':inline(docbefore)==inline(docafter),'historical_NTFS_rows_exact':historical(docbefore)==historical(docafter),'dated_amendment_body_exact':oldbody==newbody,'scope_disposition':'CLOSED source review, runtime/notification amendment only; no Linux deployment, delivery or wholephase acceptance'},
 'current_context_pins':{p:sha(source(p)) if (root/p).exists() else 'PATH_NOT_PRESENT' for p in dependencies},
 'context_limit':'Local AST/global import binding proof qualifies old normal/ALGO namespace against OWN6. External dependency pins captured, not claimed unchanged merely from AST; authoritative same-source integration/native remains ROOT responsibility.',
 'native_executed':0,'product_imports_executed':0,'mutations_executed':0,'phase_acceptance':False
}
(out/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'pins_match':all(x['match'] for x in pins.values()),'namespace':{k:v for k,v in proof['namespace'].items() if k!='new_names'},'properties':proof['old_properties'],'doc':proof['doc'],'proof_sha256':sha((out/'source-proof.json').read_bytes())},indent=2))

