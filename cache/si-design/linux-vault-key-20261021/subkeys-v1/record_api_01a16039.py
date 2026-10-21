"""Record exact installed API on existing immutable images; no candidate rerun."""
from pathlib import Path
import concurrent.futures
import hashlib
import json
import subprocess

here = Path(__file__).resolve().parent
out = here / "api-run0001"
out.mkdir()
probe = '''import cryptography,inspect,json,os,platform
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
assert cryptography.__version__=="50.0.2"
assert os.getuid()==os.getgid()==1000 and os.path.expanduser("~")=="/home/tester"
key=memoryview(bytes(range(32))); target=bytearray(32)
written=HKDF(hashes.SHA256(),32,salt=None,info=b"public API probe").derive_into(key,target)
assert type(written)is int and written==32
a=AESGCM(target);key.release()
for i in range(len(target)):target[i]=0
print(json.dumps({"cryptography":cryptography.__version__,"HKDF_signature":str(inspect.signature(HKDF)),"derive_into_signature":str(inspect.signature(HKDF.derive_into)),"AESGCM_signature":str(inspect.signature(AESGCM)),"derive_into_accepts_readonly_memoryview_mutable_target":True,"AESGCM_accepts_mutable_target":True,"Python":platform.python_version(),"machine":platform.machine(),"uid":os.getuid(),"HOME":os.path.expanduser("~")},sort_keys=True))
'''
(out / "probe.py").write_bytes(probe.encode())


def run(item: tuple[str, str]) -> dict[str, object]:
    arch, image = item
    argv = ["docker", "run", "--rm", "--pull=never", "--platform", "linux/" + arch,
            "--network", "none", "--read-only", "--user", "1000:1000", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--entrypoint", "/opt/venv/bin/python", image,
            "-I", "-B", "-c", probe]
    done = subprocess.run(argv, capture_output=True, timeout=60, check=False)
    for name, data in [("stdout", done.stdout), ("stderr", done.stderr)]:
        (out / (arch + "." + name + ".txt")).write_bytes(data)
    return {"platform": arch, "image": image, "command": argv, "exit": done.returncode,
            "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
            "stderr_sha256": hashlib.sha256(done.stderr).hexdigest(),
            "result": json.loads(done.stdout) if done.returncode == 0 else None}


with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    rows = list(pool.map(run, [
        ("amd64", "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"),
        ("arm64", "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"),
    ]))
receipt = {"scope": "Installed API metadata and synthetic probe only; no candidate tests repeated",
           "network": "none", "account_mounts": False, "root_repo_mount": False, "HOME_override": False,
           "rows": rows}
(out / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
print([(r["platform"], r["exit"]) for r in rows])
assert all(r["exit"] == 0 for r in rows)
