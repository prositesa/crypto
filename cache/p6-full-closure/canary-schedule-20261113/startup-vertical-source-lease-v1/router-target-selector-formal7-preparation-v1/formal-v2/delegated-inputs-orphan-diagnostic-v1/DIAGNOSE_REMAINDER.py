"""Complete only metadata classification; preserve the initial result verbatim."""
from pathlib import Path

P = Path(__file__).parent
text = (P / "DIAGNOSE.py").read_text(encoding="utf-8")
old = "        source, optimization = subject.source_of_pyc(path)\n"
new = '''        result.setdefault("deferred_order", []).append(path.relative_to(subject.V).as_posix())
        try:
            source, optimization = subject.source_of_pyc(path)
        except RuntimeError:
            result["orphans"].append({"pyc": path.relative_to(subject.V).as_posix(),
                                      "tag_unsupported": True,
                                      "record_owners": record_members.get(path, [])})
            continue
'''
assert text.count(old) == 1
text = text.replace(old, new)
assert text.count('output = P / "RESULT.json"') == 1
text = text.replace('output = P / "RESULT.json"', 'output = P / "RESULT_REMAINDER.json"')
compile(text, str(P / "DIAGNOSE.py"), "exec")
exec(compile(text, str(P / "DIAGNOSE.py"), "exec"), globals())
