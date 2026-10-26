from pathlib import Path
import sys,subprocess,platform,sysconfig,json,compileall,importlib,importlib.resources,hashlib
assert platform.machine()=="aarch64" and platform.python_version()=="3.14.8"
py=Path("/scratch/installed/bin/python")
subprocess.run([sys.executable,"-I","-m","venv","--copies","/scratch/installed"],check=True)
argv=[str(py),"-I","-m","pip","--isolated","--disable-pip-version-check","install","--quiet","--no-index","--only-binary=:all:","--require-hashes","--no-deps","--no-cache-dir","--find-links","/locked","--find-links","/project","-r","/evidence/install.requirements"]
subprocess.run(argv,check=True)
subprocess.run([str(py),"-I","-m","pip","--isolated","check"],check=True)
check=r'''import compileall,importlib,importlib.resources,platform,sys,sysconfig,json
from pathlib import Path
from importlib import metadata
site=Path(sysconfig.get_path("purelib"))
assert str(site).startswith("/scratch/installed/")
packages=["trader","trader_domain","trader_harness","trader_shim","trader_ctl","trader_dash","trader_lab","trader_safebox"]
compiled={p:compileall.compile_dir(str(site/p),quiet=2) for p in packages}
assert all(compiled.values())
modules=["trader_domain.exchange_models","trader.admin.vault.production","trader.sys.service.app","trader.sys.service.server","trader.sys.service.selfcheck","trader_safebox.attestd"]
for name in modules:importlib.import_module(name)
resources=["attestd/data/deciders.toml","data/MANIFEST.toml","data/allowlist/kraken.json","data/ceilings.default.json","data/egress.toml","data/ladders.json","data/peers.toml","si/data/paths.toml"]
for name in resources:assert importlib.resources.files("trader_safebox").joinpath(name).read_bytes()
print(json.dumps({"machine":platform.machine(),"python":platform.python_version(),"fresh_venv":True,"project_version":metadata.version("trader-desktop"),"compiled_packages":compiled,"imported":modules,"public_resources":resources,"phase_complete":False}))
'''
subprocess.run([str(py),"-I","-c",check],check=True)
