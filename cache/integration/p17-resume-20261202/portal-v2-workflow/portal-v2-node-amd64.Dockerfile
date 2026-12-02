# Separate Linux x86 BUILD/TEST input layer; not production or P7 browser.
ARG BASE=trader-linux-test:fdb408989ec3
FROM ${BASE}
USER 0:0
RUN --network=none --mount=type=bind,source=.,target=/portal-node-inputs,ro <<'INSTALL_PORTAL_NODE'
set -eu
/usr/local/bin/python -I - <<'PYTHON'
import base64
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
inputs = Path("/portal-node-inputs")
profile = json.loads((inputs / "portal-v2-node-amd64.json").read_bytes())
if profile["schema"] != "trader.linux-gate.portal-v2-node-amd64.v1" or profile["platform"] != "linux/amd64":
    raise RuntimeError("closed Node input profile refused")
node = profile["node"]
archive = inputs / "node" / node["archive"]
if archive.stat().st_size != node["bytes"]:
    raise RuntimeError("Node archive size differs")
with archive.open("rb") as stream:
    if hashlib.file_digest(stream, "sha256").hexdigest() != node["sha256"]:
        raise RuntimeError("Node archive hash differs")
license_body = (inputs / "node" / "node-v26.5.1.LICENSE").read_bytes()
if len(license_body) != node["license_bytes"] or hashlib.sha256(license_body).hexdigest() != node["license_sha256"]:
    raise RuntimeError("Node license differs")
destination = Path("/opt/portal-node")
destination.mkdir()
with tarfile.open(archive, "r:xz") as saved:
    if saved.extractfile(node["license_member"]).read() != license_body:
        raise RuntimeError("Node license association differs")
    saved.extractall(destination, filter="data")
with (destination / node["node_member"]).open("rb") as stream:
    if hashlib.file_digest(stream, "sha256").hexdigest() != node["node_sha256"]:
        raise RuntimeError("Node binary differs")
npm = Path("/opt/portal-node-inputs/npm")
npm.mkdir(parents=True)
for row in profile["npm"]:
    source = inputs / "npm" / row["filename"]
    body = source.read_bytes()
    if len(body) != row["bytes"] or hashlib.sha256(body).hexdigest() != row["sha256"]:
        raise RuntimeError("locked npm input differs")
    if hashlib.sha512(body).digest() != base64.b64decode(row["integrity"].removeprefix("sha512-"), validate=True):
        raise RuntimeError("locked npm SRI differs")
    shutil.copyfile(source, npm / row["filename"])
PYTHON
INSTALL_PORTAL_NODE
USER 1000:1000
