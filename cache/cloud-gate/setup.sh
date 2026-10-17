#!/bin/sh
# Rebuild the cloud gate in a fresh cloud container (run as root from anywhere):
#   sh /home/user/crypto/.cache/cloud-gate/setup.sh
# CPython 3.14 from uv, /opt/venv (the gate's venv, owned by uid 1000) and /home/user/venv314 (an
# editable install for targeted runs), both from the hash-pinned locks; then /home/user/gate.
set -eu
REPO=${REPO:-/home/user/crypto}
HERE=$(cd "$(dirname "$0")" && pwd)
export UV_PYTHON_INSTALL_DIR=/opt/uvpython
uv python install 3.14 >/dev/null
PY=$(ls -d /opt/uvpython/cpython-3.14*/bin/python3.14 | head -1)
chmod -R a+rX /opt/uvpython
for V in /opt/venv /home/user/venv314; do
  [ -x "$V/bin/python" ] && continue
  "$PY" -m venv "$V"
  "$V/bin/python" -m pip install -q --isolated --no-cache-dir --no-deps --require-hashes --disable-pip-version-check -r "$REPO/requirements.lock"
  "$V/bin/python" -m pip install -q --isolated --no-cache-dir --no-deps --require-hashes --disable-pip-version-check -r "$REPO/requirements-dev.lock"
  "$V/bin/python" -m pip check
done
/home/user/venv314/bin/python -m pip install -q --no-deps --no-build-isolation -e "$REPO"
chown -R 1000:1000 /opt/venv
mkdir -p /home/user/gate && cp "$HERE/job.sh" "$HERE/drive.py" "$HERE/README.md" /home/user/gate/ && chmod 755 /home/user/gate /home/user/gate/job.sh
echo "cloud gate ready: /opt/venv/bin/python /home/user/gate/drive.py LABEL [--src TREE]"
