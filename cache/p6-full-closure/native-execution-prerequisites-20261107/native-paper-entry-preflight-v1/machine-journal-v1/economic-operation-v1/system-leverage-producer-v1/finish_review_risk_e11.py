from pathlib import Path
import ast
p=Path(__file__).with_name('remedy_review_enum_thread_e11.py');tree=ast.parse(p.read_text(encoding='utf-8'))
keep=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom,ast.Assign,ast.FunctionDef))]
ns={};exec(compile(ast.Module(body=keep,type_ignores=[]),str(p),'exec'),ns)
ns['edit']('src/trader/risk/native_paper.py',ns['risk'])
print('Risk continuation completed without reapplying earlier module edits')
