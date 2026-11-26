from pathlib import Path
import ast
import hashlib

OUT=Path(__file__).resolve().parent
old=OUT/'admin-source-only/refused-source-1e52.py'
assert hashlib.sha256(old.read_bytes()).hexdigest()=='1e52e12249a6a167ff7e2194dab1331301233d611b54469acb54bbb80dd9c9e0'
new=OUT/'admin_source_only_mode_contract_r2.py'
assert not new.exists()
s=old.read_text(encoding='utf-8')
tree=ast.parse(s)
n=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id=='NATIVE' for v in n.targets))
code=ast.literal_eval(n.value)
code=code.replace('__ORIGINAL_HELPERS__','EXTRACT_MODES = __EXTRACT_MODES__\n__ORIGINAL_HELPERS__',1)
code=code.replace('    sizes = {}\n','    sizes = {}\n    expected_modes = {}\n',1)
code=code.replace('                sizes[relative] = row["size"]','                sizes[relative] = row["size"]\n                expected_modes[relative] = EXTRACT_MODES[prefix]',1)
old_clause='''            if name in sizes:
                require(
                    values[6] == sizes[name] and stat.S_IMODE(values[2]) == 0o444,
                    "BOUND_SOURCE_SIZE_MODE",
                )'''
new_clause='''            if name in sizes:
                matches = values[6] == sizes[name] and stat.S_IMODE(values[2]) == expected_modes[name]
                if not matches:
                    # One existing-row metadata observation, then original refusal.
                    # No extra read, contents, clock, source/path value or retry.
                    print("A390-ADMIN-BOUND-ROW-REFUSAL " + canonical({
                        "relative_path": name,
                        "actual_mode": oct(stat.S_IMODE(values[2])),
                        "actual_size": values[6],
                        "expected_mode": oct(expected_modes[name]),
                        "expected_size": sizes[name],
                    }).decode("ascii"), flush=True)
                require(matches, "BOUND_SOURCE_SIZE_MODE")'''
assert old_clause in code
code=code.replace(old_clause,new_clause,1)
lines=s.splitlines(keepends=True)
s=''.join(lines[:n.lineno-1])+"NATIVE = r'''\n"+code+"'''\n"+''.join(lines[n.end_lineno:])
old_return='''    return NATIVE.replace("__ORIGINAL_HELPERS__", "\\n\\n".join(helpers))'''
new_return='''    modes = {}
    for node in ast.walk(ast.parse(gate._ROOT_ROLE_START)):  # noqa: SLF001 -- The original admitted extractor's two actual mode arguments.
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "unpack" and len(node.args) == 5:
            target = ast.literal_eval(node.args[1])
            if target in {"source", "payload"}:
                modes[target] = ast.literal_eval(node.args[4])
    if set(modes) != {"source", "payload"}:
        raise ValueError("ORIGINAL_EXTRACT_MODE_CONTRACT_REQUIRED")
    return NATIVE.replace("__EXTRACT_MODES__", repr(modes)).replace("__ORIGINAL_HELPERS__", "\\n\\n".join(helpers))'''
assert old_return in s
s=s.replace(old_return,new_return,1)
s=s.replace('EVIDENCE = OUT / "admin-source-only"','EVIDENCE = OUT / "admin-source-only-mode-contract-r2"',1)
new.write_text(s,encoding='utf-8',newline='\n')
print(str(new))
