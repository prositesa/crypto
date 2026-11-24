"""CACHE-only security receipt controls over frozen d833 test source."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "tests/unit/scaffold/test_linux_gate_brain_composed.py"
text = (ROOT / "before" / NAME).read_text(encoding="utf-8")
old = "import copy\nimport stat\n"
assert text.count(old) == 1
text = text.replace(old, "import copy\nimport errno\nimport hashlib\nimport stat\n")
old = '                "workers": [\n'
assert text.count(old) == 1
text = text.replace(old, '                "security": _security_grammar_data(pid),\n' + old)
old = '                    "stdin_sha256": "5" * 64,\n'
assert text.count(old) == 1
text = text.replace(old, '                    "stdin_sha256": hashlib.sha256(b"synthetic-stdin").hexdigest(),\n')
text += (ROOT / "security_tests.py.txt").read_text(encoding="utf-8")
(ROOT / "source" / NAME).write_text(text, encoding="utf-8", newline="\n")
