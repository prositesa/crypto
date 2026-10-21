"""Preserve old candidates; read exact kernel thread-group leader identity."""
import ast
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
old = root / 'candidates-v4d'
new = root / 'candidates-v4f'
new.mkdir()
pins = json.loads((root / 'frozen-v4d-pins.json').read_text())
for name, expected in pins.items():
    assert hashlib.sha256((old / name).read_bytes()).hexdigest() == expected
source = (old / 'install_verified_dsh.py').read_text()
needle = 'raw = (base / "stat").read_text(encoding="utf-8")'
replacement = 'raw = (base / "task" / str(pid) / "stat").read_text(encoding="utf-8")'
assert source.count(needle) == 1
source = source.replace(needle, replacement)
(new / 'install_verified_dsh.py').write_text(source, newline='\n')
tests = (old / 'test_install_verified_dsh.py').read_text()
extra = '''
    def test_known_process_identity_uses_exact_leader_task_metadata(self):
        pid = os.getpid()
        base = Path("/proc") / str(pid)
        leader = base / "task" / str(pid) / "stat"
        real_read = Path.read_text
        fields = real_read(leader, encoding="utf-8").rsplit(")", 1)[1].split()
        seen = []

        def read(target, *args, **kwargs):
            seen.append(target)
            if target == base / "stat":
                self.fail("identity must not use the emulated self-stat projection")
            return real_read(target, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            identity = installer.process_identity(pid)
        self.assertIn(leader, seen)
        self.assertEqual(identity["pid"], pid)
        self.assertEqual(identity["uid"], os.getuid())
        self.assertEqual(identity["start_ticks"], int(fields[19]))
        self.assertEqual(identity["pgid"], os.getpgid(pid))
        self.assertEqual(identity["sid"], os.getsid(pid))
        self.assertEqual(
            identity["boot_id"],
            real_read(Path("/proc/sys/kernel/random/boot_id"), encoding="ascii").strip(),
        )

    def test_missing_leader_identity_refuses_without_fallback(self):
        pid = os.getpid()
        leader = Path("/proc") / str(pid) / "task" / str(pid) / "stat"
        real_read = Path.read_text

        def read(target, *args, **kwargs):
            if target == leader:
                raise FileNotFoundError("synthetic missing known process leader")
            return real_read(target, *args, **kwargs)

        with patch.object(Path, "read_text", read):
            with self.assertRaises(FileNotFoundError):
                installer.process_identity(pid)

'''
marker = '\n\nif __name__ == "__main__":'
assert tests.count(marker) == 1
tests = tests.replace(marker, '\n' + extra + marker)
(new / 'test_install_verified_dsh.py').write_text(tests, newline='\n')
before = ast.parse((old / 'test_install_verified_dsh.py').read_text())
after = ast.parse(tests)
originals = {node.name: ast.dump(node) for node in ast.walk(before)
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
actual = {node.name: ast.dump(node) for node in ast.walk(after)
          if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert all(actual[name] == value for name, value in originals.items())
out = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in new.glob('*.py')}
(root / 'frozen-v4f-pins.json').write_text(json.dumps(out, indent=2) + '\n')
(root / 'v4f-preservation-root-01a16039.json').write_text(json.dumps({
    'source_change': 'Known process thread-group leader task/stat path only; no field normalization or tolerance',
    'old_56_test_functions_helpers_AST_exact': True,
    'new_controls': ['leader kernel metadata matches session/pgid syscalls', 'missing leader refuses without fallback'],
    'pins': out,
}, indent=2) + '\n')
print(json.dumps(out))
