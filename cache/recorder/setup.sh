set -eu
mkdir -p /data/recorder /data/tape
cd /data/recorder
if [ ! -x venv/bin/python ]; then python3 -m venv venv; fi
venv/bin/python -m pip install --disable-pip-version-check --no-cache-dir --require-hashes --only-binary :all: --no-deps -r req.txt
venv/bin/python -I -c "import websockets; print('websockets', websockets.__version__)"
chmod 755 start-recorder.sh
./start-recorder.sh
