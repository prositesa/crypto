from pathlib import Path
import ast
import sys
folder=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution/harness-composite-proposal')
names={'common.py':['validate_pack','payload_sha256'],'host.py':['prepare','execute'],'fresh_pytest.py':['main'],'inner.py':['main']}
name=sys.argv[1]
text=(folder/name).read_text(encoding='utf-8')
tree=ast.parse(text)
for n in tree.body:
    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names[name]:
        print(ast.get_source_segment(text,n))
