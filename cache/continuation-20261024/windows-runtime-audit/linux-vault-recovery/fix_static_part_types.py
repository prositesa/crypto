"""Correct the generated AST-test annotations; preserve all selected group/assertions."""
from pathlib import Path

OUT=Path(__file__).with_name('format-key-candidate')/'source/tests/unit/vault'
for name in ['test_subkeys.py','test_index_codec.py','test_file_composition.py','test_entry_payload.py','test_authenticated_payload.py']:
    p=OUT/name
    text=p.read_text()
    # Restricted to the newly added source-part selector immediately after source=.
    a=text.index('    source = ast.parse(',text.index('def test_', text.index('def test_')) if False else 0)
    b=text.index('    tree = ast.Module(body=selected, type_ignores=[])',a)
    part=text[a:b]
    part=part.replace('    names = [','    function_names = [')
    part=part.replace('    selected = [','    selected: list[ast.stmt] = [')
    part=part.replace('node.name in names','node.name in function_names')
    part=part.replace('    assert {node.name for node in selected} == set(names)', '    assert {node.name for node in selected if isinstance(node, (ast.FunctionDef, ast.ClassDef))} == set(function_names)')
    text=text[:a]+part+text[b:]
    p.write_text(text,encoding='utf-8',newline='\n')
