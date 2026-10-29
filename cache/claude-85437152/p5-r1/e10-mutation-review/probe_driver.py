"""Run each surviving mutant against the scratch probe file to prove it is not equivalent."""

import json
import re
import subprocess
import sys

sys.path.insert(0, __import__("os").path.dirname(__file__))
import mutants as m  # noqa: E402

SURVIVORS = {"V10", "V11", "V12", "V13", "V15", "V19", "V21", "V22", "V23", "X05", "X08", "X12"}
PROBE = m.HERE / "probe_survivors.py"


def run(tag: str) -> tuple[int, str]:
    cmd = [m.PY, "-I", "-B", str(m.HERE / "run.py"), "-q", "-p", "no:cacheprovider", "-rfE",
           f"--rootdir={m.ROOT}", "-c", str(m.ROOT / "pyproject.toml"),
           f"--basetemp={m.HERE / 'bt' / ('probe-' + tag)}", str(PROBE)]
    proc = subprocess.run(cmd, cwd=m.ROOT, capture_output=True, text=True, timeout=600)
    return proc.returncode, proc.stdout + proc.stderr


def main() -> None:
    originals = {path: (m.ROOT / path).read_bytes() for path in {x[2] for x in m.MUTANTS}}
    hashes = {path: m.sha(data) for path, data in originals.items()}
    code, out = run("baseline")
    print("PROBE BASELINE", code, out.strip().splitlines()[-1], flush=True)
    assert code == 0
    results = []
    for ident, label, path, old, new in m.MUTANTS:
        if ident not in SURVIVORS:
            continue
        text = originals[path].decode("utf-8")
        assert text.count(old) == 1
        target = m.ROOT / path
        try:
            target.write_bytes(text.replace(old, new).encode("utf-8"))
            code, out = run(ident)
        finally:
            target.write_bytes(originals[path])
        assert m.sha(target.read_bytes()) == hashes[path]
        failed = sorted(set(re.findall(r"^FAILED \S+::(\S+)", out, flags=re.M)))
        (m.EVIDENCE / f"probe-{ident}.log").write_text(out, encoding="utf-8")
        results.append({"id": ident, "probe_rc": code, "probe_failures": failed})
        print(ident, "rc", code, failed, flush=True)
    for path, digest in hashes.items():
        assert m.sha((m.ROOT / path).read_bytes()) == digest
    (m.EVIDENCE / "probe-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
