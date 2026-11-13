"""Apply only exact new-method linter annotations after original-body assembly."""
from pathlib import Path
import hashlib
import json
import subprocess

evidence = Path(__file__).parent
work = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
name = "src/trader/store/repos/paper.py"
path = evidence / "candidate" / name
raw = path.read_bytes()
imports = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "ruff", "check", "--select", "I", "--fix", "--output-format", "json", "--config", str(work / "pyproject.toml"), "--stdin-filename", name, "-"]
raw = subprocess.run(imports, input=raw, capture_output=True, check=True, cwd=work).stdout
argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "ruff", "format", "--config", str(work / "pyproject.toml"), "--stdin-filename", name, "-"]
formatted = subprocess.run(argv, input=raw, capture_output=True, check=True, cwd=work).stdout
check = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "ruff", "check", "--output-format", "json", "--config", str(work / "pyproject.toml"), "--stdin-filename", name, "-"]
result = subprocess.run(check, input=formatted, capture_output=True, check=False, cwd=work)
findings = json.loads(result.stdout)
lines = formatted.decode("utf-8").splitlines(keepends=True)
applied = []
for finding in findings:
    code, row = finding["code"], finding["location"]["row"]
    assert row > 5150, (code, row)
    if code in {"SLF001", "PLW0211"}:
        note = "Original issued Work/Store custody." if code == "SLF001" else "Installed original PaperRepository method."
        old_line = lines[row - 1].rstrip("\r\n")
        if code == "PLW0211":
            first_arg, rest = old_line.split(",", 1)
            indent = old_line[:len(old_line) - len(old_line.lstrip())]
            lines[row - 1] = first_arg + f",  # noqa: {code} -- {note}\n"
            if rest.strip():
                lines[row - 1] += indent + rest.lstrip() + "\n"
        else:
            lines[row - 1] = old_line + f"  # noqa: {code} -- {note}\n"
        applied.append({"row": row, "code": code})
    elif code == "RUF100":
        assert any(note in lines[row - 1] for note in ("# noqa: SLF001 -- Original last Saved identity.", "# noqa: PLW0211 -- Installed original PaperRepository method."))
        lines[row - 1] = lines[row - 1].split("# noqa:", 1)[0].rstrip() + "\n"
        applied.append({"row": row, "code": "remove_unused_local_directive"})
    else:
        raise AssertionError((code, row, finding["message"]))
path.write_text("".join(lines), encoding="utf-8", newline="\n")
print(json.dumps({"before": hashlib.sha256(raw).hexdigest(), "after": hashlib.sha256(path.read_bytes()).hexdigest(), "annotations": applied}))
