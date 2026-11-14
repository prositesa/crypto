from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-market-schema-metadata'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'native-market-schema-actual2-test1-repair-v1'
assert not E.exists()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(['git','-C',str(W),*args]).decode('utf-8').strip()

assert not git('status','--porcelain=v1')
testrel = 'tests/unit/store/test_market_schema.py'
tp = W / testrel
old = tp.read_bytes()
assert sha(old) == 'ad298a3ab70c76085942c3af1aae93eac1e5a24503c5b6395755febf2cfc0cc4'
docs = ['AGENTS.md','docs/spec/mistakes-ledger.md']
before_docs = {rel:(W/rel).read_bytes() for rel in docs}
E.mkdir()
stamp = datetime.datetime.now(datetime.UTC).isoformat()
dc = {'at':stamp,'status':'BEFORE_DOCUMENTATION_COMPANION_EDIT','parent_test_claim_sha256':'2a1196752bc1915dc9eee1d2a9c05e45005cf2defe4898f6ea028c1257cd0e3d',
      'owner':'RootP6Codex01a1d35d-6f16 / win-naji','branch':'codex/p6-market-schema-metadata',
      'before':{rel:sha(raw) for rel,raw in before_docs.items()},
      'scope':'Append one exact actual44P2F observer lesson to existing mistakes-ledger and AGENTS in same fix commit; no product decisions or original rules replaced; task branch only.'}
(E/'DOC_COMPANION_CLAIM.json').write_bytes((json.dumps(dc,indent=2)+'\n').encode('utf-8'))
ds = sha((E/'DOC_COMPANION_CLAIM.json').read_bytes())
hp = W / 'docs/HANDOFF.md'
raw = hp.read_bytes()
t = raw.decode('utf-8')
ls=t.splitlines()
ids=[i for i,l in enumerate(ls) if l.startswith('ANSWER ') and 'MARKET_SCHEMA_METADATA10 CURRENT' in l]
assert len(ids)==1
ls[ids[0]] += ' Beforefixdocs2companionclaim'+ds+' addsactualobserverlessonsinexistingAGENTS+mistakes-ledger onthisbranchonly/samefixcommit; originalrulesheld.'
new=('\n'.join(ls)+'\n').encode('utf-8')
assert hp.read_bytes()==raw
(E/'BEFORE_CLAIM_HANDOFF.md').write_bytes(raw)
hp.write_bytes(new)
subprocess.run(['git','-C',str(W),'add','--','docs/HANDOFF.md'],check=True)
subprocess.run(['git','-C',str(W),'commit','-m','Claim same-fix documentation for actual observer failures'],check=True)
subprocess.run(['git','-C',str(W),'push','origin','HEAD:codex/p6-market-schema-metadata'],check=True)
head=git('rev-parse','HEAD')
assert git('ls-remote','origin','refs/heads/codex/p6-market-schema-metadata').split()[0]==head
print('DOC_COMPANION_CLAIM_PUSHED',head,ds,flush=True)
assert tp.read_bytes()==old
s=old.decode('utf-8')
pairs=[
('    query = WriterConnection.query.__code__\n',''),
('''            opened.append((argument.settings.synchronous, threading.get_ident()))
        if (
            event == "return"
            and frame.f_code is query
            and frame.f_locals.get("sql") == "PRAGMA synchronous"
        ):
            pragmas.append(argument)
''','''            opened.append((argument.settings.synchronous, threading.get_ident()))
            # Read both genuine handles on their owning thread, after original open returns.
            pragmas.append(argument.query("PRAGMA synchronous"))
'''),
('''    assert [(1,)] in pragmas
    assert [(2,)] in pragmas
''','''    assert [(1,)] in pragmas
    assert [(2,)] in pragmas
    assert pragmas == [[(2,)], [(1,)]]
'''),
('''        self.completed: list[tuple[Future[SchemaFact], SchemaFact, threading.Event]] = []
''','''        self.completed: list[tuple[Future[SchemaFact], SchemaFact, threading.Event]] = []
        self.result_call: tuple[Future[SchemaFact], threading.Event] | None = None
'''),
('''            and event == "return"
            and frame.f_code is Future.result.__code__
''','''            and event in ("call", "return")
            and frame.f_code is Future.result.__code__
'''),
('''            future, cancelled = frame.f_locals["self"], caller.f_locals["cancelled"]
            assert type(future) is Future
            assert future is caller.f_locals["future"]
''','''            if event == "call":
                future, cancelled = frame.f_locals["self"], caller.f_locals["cancelled"]
                assert type(future) is Future
                assert future is caller.f_locals["future"]
                assert type(cancelled) is threading.Event
                assert self.result_call is None
                self.result_call = (future, cancelled)
                return
            # Future.result clears its own self in finally on Python 3.14.
            # Correlate the retained original entry with the genuine caller at return.
            assert self.result_call is not None
            future, cancelled = self.result_call
            self.result_call = None
            assert type(future) is Future
            assert future is caller.f_locals["future"]
            assert cancelled is caller.f_locals["cancelled"]
'''),
('''        assert not self.enabled
        assert len(self.completed) == 1
''','''        assert not self.enabled
        assert self.result_call is None
        assert len(self.completed) == 1
'''),
]
for a,b in pairs:
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b,1)
changed={'test_genuine_market_full_provision_reopens_normal_and_returns_fresh_readonly_schema','_FinalCallerClockFault'}
oldast=ast.parse(old.decode('utf-8'));newast=ast.parse(s)
oldnodes={getattr(n,'name',''):ast.dump(n,include_attributes=False) for n in oldast.body if hasattr(n,'name')}
newnodes={getattr(n,'name',''):ast.dump(n,include_attributes=False) for n in newast.body if hasattr(n,'name')}
assert oldnodes.keys()==newnodes.keys()
assert {k for k in oldnodes if oldnodes[k]!=newnodes[k]}==changed
for n in ast.walk(newast):
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
        try: value=ast.literal_eval(n.args[0])
        except (ValueError,TypeError): continue
        names=value.split(',') if isinstance(value,str) else value
        assert 'request' not in [x.strip() for x in names]
new=s.encode('utf-8')
reverse=s
for a,b in reversed(pairs):
    if b:
        assert reverse.count(b)==1,(a,b)
        reverse=reverse.replace(b,a,1)
    else:
        anchor='    opening = vars(WriterConnection)["open"].__func__.__code__\n'
        assert reverse.count(anchor)==1
        reverse=reverse.replace(anchor,anchor+a,1)
assert reverse.encode('utf-8')==old
lesson='''

2026-11-14 actual market observer failures: Observe each native writer mode on the original
WriterConnection.open return, on its owning thread; a particular higher-level query call is not
evidence that every mode ran that query. Preserve real FULL then NORMAL values and close/reader
checks. Python 3.14 Future.result clears its own self before its return profile event: retain the
exact Future and cancellation object at the original call event, correlate them with the genuine
caller at return, clear the retained pair, then inject the one-shot Clock fault. Do not weaken
production currentness, poisoning, deadlines or cleanup to repair an observer.
'''
ledger='''

### 2026-11-14 Root: two market metadata observers assumed an unexecuted call and live return local

Original LinuxA FIRST46 on a886cb93 was RED44PASS2FAIL/CLEAN, result586b559e. The positive
observer saw the explicit FULL query but NORMAL validation uses direct SQLite operations;
both original writer opens had already occurred. The new final-Clock control read Future.result
self at its return event, after Python3.14 had explicitly cleared it, and failed before arming
the intended fault. The test-only repair queries both genuine returned writers on their worker
thread and correlates the exact original Future call with its actual return and caller. Existing
FULL/NORMAL values, poison, primary identity, retirement and no-resurrection assertions remain;
all product source bytes and other44 passed case inputs remain held. Runtime repair is UNRUN
at this source change. Original log and fixture bytes remain in
.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/
native-market-schema-actual2-test1-repair-v1; original failure receipt is never relabelled GREEN.
'''
(E/'BEFORE_TEST.py').write_bytes(old)
assert tp.read_bytes()==old
tp.write_bytes(new)
for rel,addition in [('AGENTS.md',lesson),('docs/spec/mistakes-ledger.md',ledger)]:
    p=W/rel;orig=before_docs[rel];assert p.read_bytes()==orig
    (E/('BEFORE_'+p.name)).write_bytes(orig)
    p.write_bytes(orig+addition.encode('utf-8'))
proof={'at':stamp,'status':'SOURCE_APPLIED_STATIC_RUNTIME_PENDING','source_test_before_sha256':sha(old),'source_test_after_sha256':sha(new),
       'test_byte_inverse':True,'changed_top_level_declarations':sorted(changed),
       'all_other_test_declarations_AST_exact':True,'literal_parametrize_request_absent':True,
       'docs2_append_only':True,'docs_claim_sha256':ds,'old44_no_replay':True,
       'actual_failed2_runtime':'UNRUN_ON_THIS_FIX','product_source_changed':False}
(E/'SOURCE_PROOF.json').write_bytes((json.dumps(proof,indent=2)+'\n').encode('utf-8'))
print('SOURCE_APPLIED',sha(new),sha((E/'SOURCE_PROOF.json').read_bytes()),flush=True)
