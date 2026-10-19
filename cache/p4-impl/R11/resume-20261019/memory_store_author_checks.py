"""Narrow author checks; every invocation preserves its original candidate."""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[4]
BASE = pathlib.Path(__file__).resolve().parent
FILES = ("src/trader/risk/memory_store.py", "tests/unit/risk/test_memory_store.py")
WATCHED = (*FILES, "src/trader/risk/reservations.py", "src/trader_domain/risk_replay.py",
           "src/trader_domain/risk_reservations.py", "src/trader_domain/risk_ports.py",
           "src/trader_domain/risk_records.py", "src/trader_domain/risk_verdict.py")


def main():
    mode = sys.argv[1]
    out = BASE / ("memory-store-" + mode + "-" + uuid.uuid4().hex)
    out.mkdir()
    sources = {}
    for name in WATCHED:
        data = (ROOT / name).read_bytes()
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        sources[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    py = str(ROOT / ".venv/Scripts/python.exe")
    if mode == "statics":
        commands = [
            [py, "-I", "-m", "ruff", "format", *FILES],
            [py, "-I", "-m", "ruff", "check", *FILES],
            [py, "-I", "-m", "mypy", "--strict", *FILES],
        ]
    elif mode in ("pytest", "diagnostic"):
        code = '''import sys,json,pathlib,hashlib,platform,os
sys.path[:0]=['src','.']
import pytest
code=pytest.main(sys.argv[2:])
from hypothesis import settings
names=['trader.risk.memory_store','trader.risk.reservations','trader_domain.risk_replay','trader_domain.risk_reservations','trader_domain.risk_ports','trader_domain.risk_records','trader_domain.risk_verdict','tests.unit.risk.test_memory_store']
proof={}
for name in names:
    module=sys.modules.get(name)
    path=getattr(module,'__file__',None)
    proof[name]=None if path is None else {'path':str(pathlib.Path(path).resolve()),'sha256':hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()}
pathlib.Path(sys.argv[1]).write_text(json.dumps({'python':sys.version,'platform':platform.platform(),'executable':sys.executable,'HYPOTHESIS_PROFILE':os.environ.get('HYPOTHESIS_PROFILE'),'actual_max_examples':settings.default.max_examples,'imports':proof},indent=2)+'\\n',encoding='utf-8')
raise SystemExit(code)
'''
        commands = [[py, "-I", "-B", "-X", "utf8", "-c", code,
                     str(out / "runtime.json"), *(sys.argv[2:] or [FILES[1]]),
                     "--basetemp", str(out / "tmp"), "--junitxml", str(out / "tests.xml")]]
    else:
        raise ValueError(mode)
    result = {"mode": mode, "sources_before": sources, "commands": [], "scope": "author focused only"}
    env = dict(os.environ, HYPOTHESIS_PROFILE="gate", PYTHONDONTWRITEBYTECODE="1")
    for index, argv in enumerate(commands):
        try:
            run = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60 if mode == "diagnostic" else 180)
            entry = {"argv": argv, "exit_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr}
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or b""
            stderr = exc.stderr or b""
            entry = {"argv": argv, "exit_code": None, "error": "INFRA timeout", "stdout": stdout.decode("utf-8") if isinstance(stdout, bytes) else stdout, "stderr": stderr.decode("utf-8") if isinstance(stderr, bytes) else stderr}
        (out / f"command-{index}.stdout.txt").write_text(entry["stdout"], encoding="utf-8")
        (out / f"command-{index}.stderr.txt").write_text(entry["stderr"], encoding="utf-8")
        result["commands"].append(entry)
    result["sources_after"] = {name: {"sha256": hashlib.sha256((ROOT/name).read_bytes()).hexdigest(), "bytes": (ROOT/name).stat().st_size} for name in WATCHED}
    result["watched_unchanged"] = result["sources_before"] == result["sources_after"]
    (out / "receipt.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(out)
    for item in result["commands"]:
        print(item["exit_code"], item["stdout"], item["stderr"])


if __name__ == "__main__":
    main()
