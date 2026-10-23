"""SB-SI3-CONS informational probe: which imports add top-level modules outside the stdlib and
cryptography (the shape of the frozen test_boundary.py:148-157 runtime-closure check).

Host side (no argument): runs this same file inside the gate image (no network, uid 1000,
read-only, the candidate tree mounted read-only) and records evidence/probe-crypto-closure.json.
Container side (argument "inner"): one fresh ``python -I`` per import set, as the frozen test does.
Run: C:/Python314/python.exe -I probe_crypto_closure.py
"""

import json
import subprocess
import sys
from pathlib import Path

IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
SETS = [
    [],
    ["cryptography"],
    ["cryptography.exceptions"],
    ["cryptography.hazmat.primitives.hashes"],
    ["cryptography.hazmat.primitives.kdf.hkdf"],
    ["cryptography.hazmat.primitives.ciphers.aead"],
    ["trader_safebox.vault.subkeys"],
    ["trader_safebox.vault.envelope"],
    ["trader_safebox.vault.entry_payload"],
    ["trader_safebox.vault.fileformat"],
    ["trader_safebox.vault.filevault"],
    ["trader_safebox.vault.vaultkey"],
    ["trader_safebox._duration"],
]
CHILD = (
    "import importlib, sys\n"
    "sys.path.insert(0, '/source/src')\n"
    "for name in {names!r}:\n"
    "    importlib.import_module(name)\n"
    "sys.stdout.write(chr(10).join(sorted(sys.modules)))\n"
)


def inner() -> int:
    def loaded(names: list[str]) -> set[str]:
        done = subprocess.run([sys.executable, "-I", "-c", CHILD.format(names=names)],
                              capture_output=True, text=True, check=False,
                              cwd="/tmp")
        if done.returncode != 0:
            raise RuntimeError(done.stderr[-400:])
        return {n.split(".", 1)[0] for n in done.stdout.split()}

    import cryptography

    base = loaded([])
    result = {"cryptography": cryptography.__version__, "python": sys.version.split()[0],
              "note": "fresh python -I per set; /source/src (the candidate tree) first on sys.path",
              "added_outside_stdlib_cryptography_and_trader_safebox": {}}
    for names in SETS[1:]:
        added = loaded(names) - base - {"cryptography", "trader_safebox"}
        result["added_outside_stdlib_cryptography_and_trader_safebox"][",".join(names)] = sorted(
            added - set(sys.stdlib_module_names))
    print("PROBE " + json.dumps(result, sort_keys=True))
    return 0


def host() -> int:
    here = Path(__file__).resolve()
    candidate = here.parents[1]
    command = [
        "docker", "run", "--rm", "--pull=never", "--network", "none", "--user", "1000:1000",
        "--read-only", "--tmpfs", "/tmp:rw,mode=1777,size=67108864", "--env", "HOME=/tmp",
        "--mount", f"type=bind,source={candidate / 'tree'},target=/source,readonly",
        "--mount", f"type=bind,source={here.parent},target=/tools,readonly",
        "--entrypoint", "/opt/venv/bin/python", IMAGE, "-I", f"/tools/{here.name}", "inner",
    ]
    done = subprocess.run(command, capture_output=True, check=False, timeout=600)
    probe = None
    for line in done.stdout.decode().splitlines():
        if line.startswith("PROBE "):
            probe = json.loads(line[6:])
    record = {"command": command, "exit": done.returncode, "image": IMAGE, "probe": probe,
              "stderr_tail": done.stderr.decode("utf-8", "replace")[-800:]}
    out = candidate / "evidence" / "probe-crypto-closure.json"
    out.write_bytes((json.dumps(record, indent=1) + "\n").encode())
    print(json.dumps(record["probe"], indent=1) if probe else record)
    return 0 if probe else 1


if __name__ == "__main__":
    raise SystemExit(inner() if sys.argv[1:] == ["inner"] else host())
