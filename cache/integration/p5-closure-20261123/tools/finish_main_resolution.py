import ast
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

repo=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canonical=Path('C:/Users/NSDAA/CRYPTO')
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],check=True,env=env,capture_output=True,text=True,encoding='utf-8').stdout
paths=git('diff','--name-only','--diff-filter=U').splitlines()
assert len(paths)==22
path=repo/'tests/unit/service/test_app.py'
text=path.read_text(encoding='utf-8')
tree=ast.parse(text)
seen={}
removed=[]
for node in tree.body:
    if not isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)): continue
    if node.name in seen:
        assert ast.dump(node,include_attributes=False)==ast.dump(seen[node.name],include_attributes=False),node.name
        start=min([node.lineno,*[d.lineno for d in node.decorator_list]])-1
        removed.append((start,node.end_lineno,node.name))
    else: seen[node.name]=node
lines=text.splitlines(keepends=True)
for start,end,name in reversed(removed): del lines[start:end]
path.write_text(''.join(lines),encoding='utf-8',newline='')
evidence=canonical/'.cache/integration/p5-closure-20261123/main-merge'
for name in paths:
    text=(repo/name).read_text(encoding='utf-8')
    assert '<<<<<<< HEAD' not in text and '>>>>>>> origin/main' not in text,name
    if name.endswith('.py'):
        tree=ast.parse(text)
        names=[n.name for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))]
        assert len(names)==len(set(names)),name
old=(evidence/'AGENTS.md.ours').read_text(encoding='utf-8')
current='\n'.join((repo/name).read_text(encoding='utf-8') for name in ('AGENTS.md','docs/spec/lessons.md','docs/spec/dev-error-protection.md'))
missing=[p for p in old.split('\n\n') if p.strip() and p not in current]
(evidence/'carrier-agents-paragraphs-not-verbatim-in-current-rules.json').write_text(json.dumps(missing,indent=2),encoding='utf-8')
print('Duplicate identical test declarations removed:',[x[2] for x in removed])
print('Old AGENTS paragraphs absent verbatim from current rules:',len(missing))
for value in missing: print(value[:150].replace('\n',' '))
manifest={'utc':datetime.now(timezone.utc).isoformat(),'ours':git('rev-parse','HEAD').strip(),'main':git('rev-parse','MERGE_HEAD').strip(),'paths':paths,'duplicate_identical_tests_removed':[x[2] for x in removed],'qualification':'UNRUN','source_originals':'per-path .ours/.main files','resolutions':'current canonical AGENTS/HANDOFF; union decisions and full main ledger prefix+missing carrier paragraphs; source changes per resolve_main_merge.py; main native proc census + P5 UTF8 Uid parsing; actual merged pins; retained both snapshot/target controls'}
(evidence/'resolution.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('All resolved Python parses; module definitions unique. All original conflict inputs preserved.')
