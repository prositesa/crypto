from pathlib import Path
import ast
import hashlib
import json

ROOT=Path('C:/Users/NSDAA/CRYPTO')
Q=Path(__file__).resolve().parent
original=ROOT/'.cache/p6-full-closure/native-image-channel-profile-20261107/scope-companion/run_once.py'
text=original.read_text(encoding='utf-8')
selectors=(Q/'SELECTORS.txt').read_text(encoding='utf-8').splitlines()
source=ROOT/'.claude/worktrees/p5-native-position-facts'
minimum=0
for selector in selectors:
    name,*parts=selector.split('::')
    tree=ast.parse((source/name).read_text(encoding='utf-8'),filename=name)
    if parts:
        assert len(parts)==1
        assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==parts[0] for n in tree.body)==1
        minimum+=1
    else:
        minimum+=sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in tree.body)
replacements={
"WORK=ROOT/'.claude/worktrees/p5-native-channel-scope'":"WORK=ROOT/'.claude/worktrees/p5-native-position-facts'",
"FROZEN=Q/'frozen-68855'":"FROZEN=Q/'frozen-822b9'",
"HEAD='688551d9d660cd3e423a9e6c5fb2378e7126cfac'":"HEAD='822b908c2a2f78ae846016a672e8308fadf533c0'",
"LABEL='P5-CHANNEL-SCOPE4-68855-B'":"LABEL='P5-POSITION-FACTS-822B9-B'",
"'expected_cases':4":"'minimum_test_functions':"+str(minimum),
"report.get('outcomes')=={'passed':4}":"set(report.get('outcomes',{}))=={'passed'} and report['outcomes']['passed']>="+str(minimum),
"'native_Root_import_accepted':False":"'native_Root_import_accepted':False",
}
for old,new in replacements.items():
    if old==new:
        continue
    assert old in text,old
    text=text.replace(old,new)
assert 'expected_cases' not in text and '68855' not in text and '688551d9' not in text
ast.parse(text)
target=Q/'run_once.py'
assert not target.exists()
target.write_text(text,encoding='utf-8')
(Q/'NATIVE_CALLER_PREFLIGHT.json').write_text(json.dumps({'status':'PRE_NATIVE_LITERAL_AST_AND_CALLER_GUARDS_READY','source':'822b908c2a2f78ae846016a672e8308fadf533c0','minimum_test_functions':minimum,'selectors':selectors,'caller_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'original_guard_caller_sha256':hashlib.sha256(original.read_bytes()).hexdigest(),'no_test_import':True,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'minimum_test_functions':minimum,'caller_sha256':hashlib.sha256(target.read_bytes()).hexdigest()}),flush=True)
