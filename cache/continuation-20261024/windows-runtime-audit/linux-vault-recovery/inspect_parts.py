from pathlib import Path
import ast
import sys

ROOT = Path(__file__).resolve().parents[4]
base = ROOT / '.cache/si-impl/SI3/candidate/tree'
mode = sys.argv[1]
if mode == 'tests':
    for p in sorted((base/'tests/safebox/vault').glob('test_*.py')):
        if p.stem not in {'test_vault_key', 'test_key_intake', 'test_file_header', 'test_subkeys', 'test_authenticated_payload', 'test_entry_payload', 'test_index_codec', 'test_composition'}:
            continue
        s=p.read_text()
        print('\nFILE',p.name)
        t=ast.parse(s)
        for n in t.body:
            if isinstance(n,(ast.Import,ast.ImportFrom)):
                print(ast.get_source_segment(s,n))
            elif isinstance(n,(ast.FunctionDef,ast.ClassDef)):
                if any(x in n.name for x in ('source','import','module','crypto','struct','placement')):
                    print(ast.get_source_segment(s,n))
        for i,line in enumerate(s.splitlines(),1):
            if any(x in line for x in ('setattr(', '_codec.', '_envelope.', '_entry.', '__file__', '__module__', 'co_name')):
                print(i,line)
elif mode == 'definitions':
    for p in sorted((base/'src/trader_safebox/vault').glob('*.py')):
        if p.stem not in {'vaultkey','fileformat','subkeys','envelope','entry_payload','index_codec','composition'}:
            continue
        print('\nFILE',p.name)
        s=p.read_text()
        for n in ast.parse(s).body:
            if isinstance(n,(ast.Import,ast.ImportFrom)):
                print(ast.get_source_segment(s,n))
            elif isinstance(n,(ast.FunctionDef,ast.ClassDef)):
                print(type(n).__name__,n.name)
            elif isinstance(n,(ast.Assign,ast.AnnAssign,ast.TypeAlias)):
                print(ast.unparse(n).splitlines()[0])
elif mode == 'file':
    for name in sys.argv[2:]:
        p=ROOT/name
        print('\nFILE',name)
        print(p.read_text())
elif mode == 'search':
    p=ROOT/sys.argv[2]
    needle=sys.argv[3]
    s=p.read_text()
    for n in ast.parse(s).body:
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and needle in ast.get_source_segment(s,n):
            print(ast.get_source_segment(s,n))
