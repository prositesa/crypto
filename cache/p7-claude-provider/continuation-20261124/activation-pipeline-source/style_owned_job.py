import ast
from pathlib import Path

p = Path(__file__).parent / 'source/deploy/router/sbox_release.py'
s = p.read_text(); lines = s.splitlines(); tree = ast.parse(s)
owner = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_owned_job')
for n in ast.walk(owner):
    if isinstance(n, ast.Raise) and n.exc is not None and isinstance(n.exc, ast.Call):
        lines[n.lineno - 1] += '  # noqa: TRY301 -- The native owner must retain this first refusal through actual retirement.'
s = '\n'.join(lines) + '\n'
old = '''            for path in (
                ROOT / "STATE",
                ROOT / self.sv / "release.tar",
                ROOT / self.sv / "MANIFEST.toml",
            ):
                descriptors.append(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC))
'''
new = '''            descriptors.extend(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
                               for path in (ROOT / "STATE", ROOT / self.sv / "release.tar",
                                            ROOT / self.sv / "MANIFEST.toml"))
'''
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8', newline='\n')
