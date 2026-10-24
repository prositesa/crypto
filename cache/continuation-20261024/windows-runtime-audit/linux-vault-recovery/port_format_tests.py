"""Port saved oracles to the actual single-importer CORE layout, without running them."""
from pathlib import Path
import ast
import json
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_format_key_candidate import BASE, OUT, PARTS, MAPS, ROOT, apply, offsets, write, sha

TEST_PART = {'test_vault_key':'vaultkey', 'test_key_intake':'vaultkey', 'test_file_header':'fileformat', 'test_subkeys':'subkeys', 'test_authenticated_payload':'envelope', 'test_entry_payload':'entry_payload', 'test_index_codec':'index_codec', 'test_composition':'composition'}
TEST_RENAME = {'test_composition':'test_file_composition'}

def source_names(part):
    tree=ast.parse((BASE/f'src/trader_safebox/vault/{part}.py').read_text())
    return {MAPS[part].get(n.name,n.name) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}

def imports_and_attributes(text):
    tree=ast.parse(text)
    pos=offsets(text)
    edits=[]
    modules={}
    for n in tree.body:
        if not isinstance(n,ast.ImportFrom) or not n.module:
            continue
        if n.module=='trader_safebox.vault':
            pieces=[]
            for a in n.names:
                part=a.name
                local=a.asname or a.name
                modules[local]=part
                target='fileformat' if part in PARTS else part
                pieces.append(f'from trader.admin.vault import {target} as {local}')
            edits.append((pos(n.lineno,n.col_offset),pos(n.end_lineno,n.end_col_offset),'\n'.join(pieces)))
        elif n.module.startswith('trader_safebox.vault.'):
            part=n.module.rsplit('.',1)[1]
            target='fileformat' if part in PARTS else part
            pieces=[]
            for a in n.names:
                new=MAPS.get(part,{}).get(a.name,a.name)
                local=a.asname or a.name
                pieces.append(new+(f' as {local}' if local!=new else ''))
            edits.append((pos(n.lineno,n.col_offset),pos(n.end_lineno,n.end_col_offset),f'from trader.admin.vault.{target} import '+', '.join(pieces)))
    for n in ast.walk(tree):
        if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id in modules:
            new=MAPS.get(modules[n.value.id],{}).get(n.attr,n.attr)
            if new!=n.attr:
                edits.append((pos(n.lineno,n.col_offset),pos(n.end_lineno,n.end_col_offset),n.value.id+'.'+new))
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='setattr' and len(n.args)>=2 and isinstance(n.args[0],ast.Name) and isinstance(n.args[1],ast.Constant):
            part=modules.get(n.args[0].id)
            value=n.args[1].value
            new=MAPS.get(part,{}).get(value,value)
            if value!=new:
                x=n.args[1]
                edits.append((pos(x.lineno,x.col_offset),pos(x.end_lineno,x.end_col_offset),repr(new)))
    return apply(text,edits).replace('trader_safebox','trader')

def replace_function(text,name,replacement):
    node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name==name)
    pos=offsets(text)
    return apply(text,[(pos(node.lineno,0),pos(node.end_lineno,node.end_col_offset),replacement.strip())])

def selected_tree_code(alias,part):
    return f'''    source = ast.parse(Path({alias}.__file__).read_text(encoding="utf-8"))
    names = {sorted(source_names(part))!r}
    selected = [node for node in source.body if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names]
    assert {{node.name for node in selected}} == set(names)
    tree = ast.Module(body=selected, type_ignores=[])
'''

STATIC = {
'test_file_header': ('test_header_reader_has_only_struct_dataclass_and_owned_error_dependencies', '''def test_header_reader_has_only_struct_dataclass_and_owned_error_dependencies() -> None:
    source = ast.parse(Path(fileformat.__file__).read_bytes())
    reader = next(node for node in source.body if isinstance(node, ast.FunctionDef) and node.name == "read_header")
    calls = {node.func.id for node in ast.walk(reader) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert calls == {"type", "len", "VaultHeader"}
    attributes = {node.attr for node in ast.walk(reader) if isinstance(node, ast.Attribute)}
    assert attributes == {"unpack_from", "body_len", "magic", "format_version", "aead_id", "kdf_id", "flags"}
    assert not any(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(reader))
'''),
'test_subkeys': ('test_new_module_has_only_the_closed_derivation_dependencies_and_no_io', '''def test_new_module_has_only_the_closed_derivation_dependencies_and_no_io() -> None:
'''+selected_tree_code('m','subkeys')+'''    calls = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert not calls.intersection({"open", "print", "eval", "exec", "getattr", "setattr"})
    assert not any(isinstance(node, ast.Attribute) and node.attr in {"render_text", "environ", "getenv", "encrypt", "decrypt", "write_bytes", "read_bytes"} for node in ast.walk(tree))
    assert {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"HKDF", "AESGCM"}} == {"HKDF", "AESGCM"}
'''),
'test_authenticated_payload': ('test_no_clock_io_json_environment_export_or_other_project_imports', '''def test_no_clock_io_json_environment_export_or_other_project_imports() -> None:
'''+selected_tree_code('m','envelope')+'''    calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not calls.intersection({"open", "print", "eval", "exec", "getattr", "setattr", "HKDF", "derive", "encode_index", "decode_index"})
    assert not any(isinstance(n, ast.Attribute) and n.attr in {"render_text", "environ", "getenv", "write_bytes", "read_bytes", "time_ns"} for n in ast.walk(tree))
    assert dataclasses.is_dataclass(Subkeys)
    assert type(bundle().index) is AESGCM
'''),
'test_entry_payload': ('test_module_has_closed_imports_and_no_io_json_clock_reveal', '''def test_module_has_closed_imports_and_no_io_json_clock_reveal() -> None:
'''+selected_tree_code('subject','entry_payload')+'''    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {"open", "print", "eval", "exec", "getattr", "json", "time", "os", "EntryRecord", "VaultIndex", "HKDF", "encode_index", "decode_index"}
    assert not any(isinstance(node, ast.Attribute) and node.attr == "reveal" for node in ast.walk(tree))
'''),
'test_index_codec': ('test_only_four_functions_and_no_crypto_secret_io_clock_wire_registry', '''def test_only_four_functions_and_no_crypto_secret_io_clock_wire_registry() -> None:
'''+selected_tree_code('subject','index_codec')+'''    public = {node.name for node in tree.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")}
    assert public == {"make_record", "make_index", "encode_index", "decode_index"}
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {"Secret", "AESGCM", "HKDF", "open_value", "seal_value", "open_payload", "seal_payload", "open", "print", "eval", "exec", "getattr", "asdict", "time", "os", "RECORD_TYPES"}
'''),
'test_composition': ('test_only_four_wrappers_no_crypto_io_clock_plaintext_copy_or_consume', '''def test_only_four_wrappers_no_crypto_io_clock_plaintext_copy_or_consume() -> None:
'''+selected_tree_code('subject','composition')+'''    assert {node.name for node in tree.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")} == {"seal_index_file", "open_index_file", "seal_entry_record", "open_entry_record"}
    assert not any(isinstance(node, ast.Attribute) and node.attr in {"reveal", "wipe", "view", "encrypt", "decrypt"} for node in ast.walk(tree))
    assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"Secret", "bytearray", "AESGCM", "HKDF", "open", "print"} for node in ast.walk(tree))
'''),
}

def main():
    manifest=[]
    for name,part in TEST_PART.items():
        p=BASE/f'tests/safebox/vault/{name}.py'
        raw=p.read_bytes()
        text=imports_and_attributes(raw.decode())
        changes=['CORE namespace/module binding only']
        if name in STATIC:
            old,new=STATIC[name]
            text=replace_function(text,old,new)
            changes.append('single-importer placement: exact original leaf function group, global import closure separately pinned by test_linux_vault_vectors')
        if name=='test_entry_payload':
            text=text.replace('frame.f_code.co_name == "_refuse"','frame.f_code.co_name == "_value_refuse"')
            text=text.replace('own_frames == ["seal_value", "_refuse"]','own_frames == ["seal_value", "_value_refuse"]')
        if name=='test_key_intake':
            text=text.replace('from tests.safebox.vault.support import leaked_fragments, renderings\n','')
            # The independently implemented synthetic leak oracle is carried locally,
            # avoiding a production scrubber oracle and a thirteenth source path.
            support=(BASE/'tests/safebox/vault/support.py').read_text()
            support_tree=ast.parse(support)
            definitions='\n\n'.join(ast.get_source_segment(support,n) for n in support_tree.body if isinstance(n,ast.FunctionDef) and n.name in {'renderings','leaked_fragments'})
            text=text.replace('import base64\n','import base64\nimport binascii\nfrom collections.abc import Iterable\nfrom urllib.parse import quote\n')
            text=text.replace('from trader.admin.vault import vaultkey as vaultkey','from trader.admin.vault import vaultkey as vaultkey')
            first_function=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef))
            lines=text.splitlines(keepends=True)
            text=''.join(lines[:first_function.lineno-1])+'FRAGMENT_CHARS = 10\n\n\n'+definitions+'\n\n\n'+''.join(lines[first_function.lineno-1:])
            changes.append('two exact independent support functions moved into owned test; no new helper module')
        target=f'tests/unit/vault/{TEST_RENAME.get(name,name)}.py'
        compile(text,target,'exec')
        write(OUT/'source'/target,text)
        manifest.append({'path':target,'original':str(p.relative_to(ROOT)),'original_sha256':sha(raw),'adaptations':changes})
    shutil.copyfile(Path(__file__).with_name('format-key-proposal')/'linux_vault_v1.json',OUT/'source/tests/fixtures/vault/linux_vault_v1.json') if (OUT/'source/tests/fixtures/vault').exists() else None
    fixture=OUT/'source/tests/fixtures/vault/linux_vault_v1.json'
    fixture.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(Path(__file__).with_name('format-key-proposal')/'linux_vault_v1.json',fixture)
    write(OUT/'proof/test-adaptations.json',json.dumps(manifest,indent=2)+'\n')

if __name__=='__main__':
    main()
