"""Build the gate image exactly as scripts/linux_gate.py ensure_image() does (same Dockerfile, locks,
pinned base digest, label and tag), adding only host networking and the sandbox proxy as build-time
args (predefined proxy ARGs are not stored in the image). usage: build_image.py [amd64|arm64]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/home/user/crypto")
from scripts import linux_gate as g
arch = sys.argv[1] if len(sys.argv) > 1 else "amd64"
tag, key = g.runner_tag(arch)
with tempfile.TemporaryDirectory(prefix="linux-runner-") as tmp:
    ctx = Path(tmp)
    shutil.copyfile(g.DOCKERFILE, ctx / "Dockerfile")
    for name in g.IMAGE_LOCKS:
        shutil.copyfile(g.ROOT / name, ctx / name)
    args = g.build_args(arch, tag, key, ctx)
    proxy = os.environ["HTTPS_PROXY"]
    extra = ["--network=host"]
    for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        extra += ["--build-arg", f"{k}={proxy}"]
    for k in ("no_proxy", "NO_PROXY"):
        extra += ["--build-arg", f"{k}={os.environ.get('NO_PROXY', '')}"]
    cmd = [*args[:2], *extra, *args[2:]]
    print(" ".join(cmd), flush=True)
    sys.exit(subprocess.run(cmd).returncode)
