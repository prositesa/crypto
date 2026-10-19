"""Rebuild the cloud's CA-mounted variant of the project's pinned Linux gate image."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

CONTEXT = Path(__file__).resolve().parent
ROOT = CONTEXT.parents[3]
sys.path.insert(0, str(ROOT))
from scripts import linux_gate as gate

text = (ROOT / 'scripts/linux-runner.Dockerfile').read_text(encoding='utf-8')
old = 'RUN python -m venv /opt/venv'
if text.count(old) != 1:
    raise RuntimeError('runner changed; review its CA mount before rebuilding')
text = text.replace(old, 'RUN --mount=type=secret,id=proxy_ca,required=true,target=/run/proxy-ca.pem,mode=0444 python -m venv /opt/venv')
text = text.replace('pip install --isolated', 'pip install --cert /run/proxy-ca.pem --isolated')
(CONTEXT / 'Dockerfile').write_text(text, encoding='utf-8')
for name in gate.IMAGE_LOCKS:
    shutil.copyfile(ROOT / name, CONTEXT / name)
args = ['docker','build','--platform','linux/amd64','--progress=plain',
        '--secret','id=proxy_ca,src=/etc/ssl/certs/ca-certificates.crt',
        '--build-arg','BASE=' + gate.base_reference('amd64'),
        '--build-arg','PIP_COMPILE=--compile','--tag','trader-linux-test-cloud:r8-ca',str(CONTEXT)]
env = dict(os.environ, BUILDX_CONFIG=str(ROOT.parent / 'shared/docker-buildx'))
with (CONTEXT / 'build.log').open('w', encoding='utf-8') as log:
    subprocess.run(args, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
