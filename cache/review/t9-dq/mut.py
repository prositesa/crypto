"""Mutation harness of the T9 data-quality adversary review. Works ONLY on the copy under work/.

Every mutant: read the file, replace exactly one occurrence of ``old`` by ``new``, run the named
pytest targets, restore the file in ``finally`` (bytes, so no CRLF), append to results.jsonl.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.cache/review/t9-dq")
WORK = ROOT / "work"
PY = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
TIMEOUT_S = 240

MQ = "src/trader_domain/market_quality.py"
KEYS = "src/trader/config/keys.py"
CONS = "src/trader/config/consistency.py"
DOMAIN_TESTS = [
    "tests/unit/domain/test_market_quality.py",
    "tests/unit/domain/test_market_quality_rules.py",
    "tests/unit/domain/test_market_quality_aggregation.py",
    "tests/unit/domain/test_market_quality_properties.py",
]
CONFIG_TESTS = ["tests/unit/config/test_market_data_keys.py", "tests/unit/config/test_defaults.py"]


def run_pytest(targets: list[str]) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WORK / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("PYTHONUTF8", None)
    cmd = [PY, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--no-header", *targets]
    try:
        proc = subprocess.run(  # noqa: S603
            cmd, cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=TIMEOUT_S, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout if isinstance(exc.stdout, str) else ""
        return 124, "TIMEOUT\n" + out[-1500:]
    return proc.returncode, proc.stdout + proc.stderr


def classify(code: int, out: str) -> tuple[str, str]:
    failed = [line for line in out.splitlines() if line.startswith(("FAILED", "ERROR"))]
    first = failed[0][:260] if failed else ""
    if code == 0:
        return "SURVIVED", ""
    if code == 124:
        return "TIMEOUT", first
    if code == 1:
        return "KILLED", first
    return f"EXIT{code}", first or out[-500:]


def run_one(m: dict) -> dict:
    path = WORK / m["file"]
    original = path.read_bytes()
    text = original.decode("utf-8")
    old, new = m["old"], m["new"]
    count = text.count(old)
    if count != 1:
        return {"id": m["id"], "verdict": f"NOAPPLY(count={count})", "desc": m["desc"]}
    mutated = text.replace(old, new, 1)
    if mutated == text:
        return {"id": m["id"], "verdict": "NOCHANGE", "desc": m["desc"]}
    started = time.time()
    try:
        path.write_bytes(mutated.encode("utf-8"))
        targets = m.get("targets") or (CONFIG_TESTS if m["file"] != MQ else DOMAIN_TESTS)
        code, out = run_pytest(targets)
    finally:
        path.write_bytes(original)
    verdict, first = classify(code, out)
    return {"id": m["id"], "desc": m["desc"], "verdict": verdict, "first_failure": first,
            "secs": round(time.time() - started, 1)}


def main() -> None:
    sys.path.insert(0, str(ROOT))
    import importlib  # noqa: PLC0415

    module_name = os.environ.get("MUT_MODULE", "mutants")
    mutants = importlib.import_module(module_name)

    wanted = set(sys.argv[1:])
    results = ROOT / ("results.jsonl" if module_name == "mutants" else f"results_{module_name}.jsonl")
    for m in mutants.MUTANTS:
        if wanted and m["id"] not in wanted:
            continue
        result = run_one(m)
        with results.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(result) + "\n")
        print(result["id"], result["verdict"], result.get("first_failure", "")[:140], flush=True)


if __name__ == "__main__":
    main()
