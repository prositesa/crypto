"""Keep v4d intact; correct only the session identity source and add controls."""
import ast
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
old = root / 'candidates-v4d'
new = root / 'candidates-v4e'
new.mkdir()
pins = json.loads((root / 'frozen-v4d-pins.json').read_text())
for name, expected in pins.items():
    assert hashlib.sha256((old / name).read_bytes()).hexdigest() == expected
source = (old / 'install_verified_dsh.py').read_text()
needle = '"sid": int(fields[3]),'
assert source.count(needle) == 1
source = source.replace(needle, '"sid": os.getsid(pid),')
(new / 'install_verified_dsh.py').write_text(source, newline='\n')
tests = (old / 'test_install_verified_dsh.py').read_text()
extra = '''
    def test_session_identity_uses_kernel_query_when_proc_view_differs(self):
        pid = os.getpid()
        path = Path("/proc") / str(pid) / "stat"
        real_read = Path.read_text
        raw = real_read(path, encoding="utf-8")
        head, tail = raw.rsplit(")", 1)
        fields = tail.split()
        fields[3] = "0"
        different_view = head + ") " + " ".join(fields)

        def read(target, *args, **kwargs):
            return different_view if target == path else real_read(target, *args, **kwargs)

        with (
            patch.object(Path, "read_text", read),
            patch.object(installer.os, "getsid", return_value=pid) as kernel_session,
        ):
            identity = installer.process_identity(pid)
        self.assertEqual(identity["sid"], pid)
        self.assertEqual(identity["pid"], pid)
        self.assertEqual(identity["uid"], os.getuid())
        self.assertEqual(identity["start_ticks"], int(fields[19]))
        self.assertEqual(identity["pgid"], int(fields[2]))
        self.assertEqual(
            identity["boot_id"],
            real_read(Path("/proc/sys/kernel/random/boot_id"), encoding="ascii").strip(),
        )
        kernel_session.assert_called_once_with(pid)

    def test_session_kernel_failure_refuses_instead_of_trusting_proc_view(self):
        with patch.object(installer.os, "getsid", side_effect=ProcessLookupError):
            with self.assertRaises(ProcessLookupError):
                installer.process_identity(os.getpid())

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
(root / 'frozen-v4e-pins.json').write_text(json.dumps(out, indent=2) + '\n')
(root / 'v4e-preservation-root-01a16039.json').write_text(json.dumps({
    'source_change': 'process_identity.sid reads os.getsid(pid), preserving all remaining identity fields and equality checks',
    'old_56_test_functions_helpers_AST_exact': True,
    'new_controls': ['kernel session differs from proc view', 'kernel failure refuses without fallback'],
    'pins': out,
}, indent=2) + '\n')
print(json.dumps(out))
