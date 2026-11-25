"""Apply only source-comment wrapping and documented legacy style compatibility pragmas."""
import ast
import json
from pathlib import Path
import re
import textwrap

path = Path('C:/Users/NSDAA/.codex/worktrees/binance-oi-recovery-20261125/CRYPTO/deploy/router/tape_recorder.py')
area = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/oi-recovery-20261125')
body = path.read_text(encoding='utf-8')
findings = json.loads((area/'promoted-ruff-round2.json').read_bytes())
tree = ast.parse(body)
doclines = set()
for node in ast.walk(tree):
    if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
        first=node.body[0]
        if isinstance(first,ast.Expr) and isinstance(first.value,ast.Constant) and isinstance(first.value.value,str):
            doclines.update(range(first.lineno,first.end_lineno+1))
reasons={
    'TID251':'Archival receive/pacing/fsync metadata; never trading clock authority.',
    'TRY400':'Preserve the existing bounded single-line public recorder error contract.',
    'FBT001':'Keep the existing positional public/helper call contract.',
    'FBT002':'Keep the existing positional public/helper call contract.',
    'FBT003':'Keep the existing best-side positional book helper contract.',
    'S101':'Existing internal file-handle invariant before append, not external authorization.',
    'S310':'Existing fixed public HTTPS source, or its offline selftest transport replacement.',
    'C901':'Preserve one existing connection/selftest lifetime and its cleanup ordering.',
    'PLR0912':'Preserve one existing connection lifetime and its cleanup ordering.',
    'PLR0913':'Existing stream options remain backward compatible.',
    'PLR0915':'Preserve one existing connection/selftest lifetime and its cleanup ordering.',
    'PLR2004':'Existing protocol/sample limit; preserve literal behavior and offline oracle.',
    'PLW0603':'Offline selftest restores these original module bindings in finally.',
    'RUF005':'Preserve existing snapshot lower-bound calculation.',
    'PERF401':'Keep explicit per-venue task registration and order.',
    'B010':'Offline selftest replaces the connect class with a factory and restores it.',
    'T201':'Standalone CLI usage and offline selftest result output.',
}
lines=body.splitlines()
byline={}
unhandled=[]
for item in findings:
    code=item['code']; number=item['location']['row']
    if code=='INP001':
        continue
    if code=='E501':
        if number not in doclines and not lines[number-1].lstrip().startswith('#'):
            unhandled.append(item)
        continue
    if code in reasons:
        byline.setdefault(number,[]).append(code)
    elif code!='I001':
        unhandled.append(item)
out=['# ruff: noqa: INP001 -- Standalone deployment payload, not an import package.']
for number,line in enumerate(lines,1):
    if number in byline:
        codes=sorted(set(byline[number]))
        if '# noqa:' in line:
            old=re.search(r'# noqa: ([A-Z0-9, ]+)',line)
            if old:
                existing=[v.strip() for v in old.group(1).split(',')]
                line=line[:old.start()]+'# noqa: '+', '.join(sorted(set(existing+codes)))+' -- '+reasons[codes[0]]
        else:
            line+='  # noqa: '+', '.join(codes)+' -- '+reasons[codes[0]]
    if len(line)>100 and number in doclines:
        indent=re.match(r'\s*',line).group()
        out.extend(textwrap.wrap(line,width=98,subsequent_indent=indent,replace_whitespace=False,drop_whitespace=True,break_long_words=False,break_on_hyphens=False))
    elif len(line)>100 and line.lstrip().startswith('#') and '# noqa' not in line:
        indent=re.match(r'\s*',line).group()
        out.extend(textwrap.wrap(line,width=98,subsequent_indent=indent+'# ',replace_whitespace=False,drop_whitespace=True,break_long_words=False,break_on_hyphens=False))
    else:
        out.append(line)
candidate='\n'.join(out)+'\n'
ast.parse(candidate)
(area/'promoted-format-candidate.py').write_text(candidate,encoding='utf-8')
print(json.dumps({'local_compatibility_pragma_lines':len(byline),'unhandled':[(v['location']['row'],v['code'],v['message']) for v in unhandled]}))
