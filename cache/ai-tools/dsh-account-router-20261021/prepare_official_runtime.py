"""Download and inspect one official pinned ARM64 wheel, never account data."""
from __future__ import annotations
import datetime
import hashlib
import json
import pathlib
import urllib.request
import zipfile

ROOT=pathlib.Path(__file__).resolve().parent
META='https://pypi.org/pypi/deepseek-harness-runtime-bin/0.2.1rc2/json'
EXPECTED='71ed869e3e9a0e3ea398521730889d2d7e154767834165f1553755818e3f2a78'
with urllib.request.urlopen(META,timeout=30) as response:
    data=json.load(response)
rows=[f for f in data['urls'] if f['filename'].endswith('manylinux_2_28_aarch64.whl')]
assert len(rows)==1
row=rows[0]
assert row['digests']['sha256']==EXPECTED
assert row['url'].startswith('https://files.pythonhosted.org/')
upload=datetime.datetime.fromisoformat(row['upload_time_iso_8601'].replace('Z','+00:00'))
assert datetime.datetime.now(datetime.UTC)-upload >= datetime.timedelta(days=3)
wheel=ROOT/row['filename']
if not wheel.exists():
    part=wheel.with_suffix(wheel.suffix+'.part')
    with urllib.request.urlopen(row['url'],timeout=90) as response,part.open('wb') as output:
        while block:=response.read(1024*1024): output.write(block)
    part.rename(wheel)
assert wheel.stat().st_size==row['size']
assert hashlib.file_digest(wheel.open('rb'),'sha256').hexdigest()==EXPECTED
out=ROOT/'runtime-0.2.1rc2-arm64'
out.mkdir(exist_ok=True)
with zipfile.ZipFile(wheel) as archive:
    for item in archive.infolist():
        target=(out/item.filename).resolve()
        assert target.is_relative_to(out.resolve())
    archive.extractall(out)
    names=archive.namelist()
bins=[p for p in names if p.endswith('/deepseek-harness-sdk-runtime-linux-arm64')]
assert len(bins)==1
binary=out/bins[0]
elf=binary.read_bytes()[:64]
assert elf[:4]==b'\x7fELF' and elf[4]==2 and int.from_bytes(elf[18:20],'little')==183
receipt={'package':data['info']['name'],'version':data['info']['version'],'metadata_url':META,
         'filename':row['filename'],'url':row['url'],'size':row['size'],'sha256':EXPECTED,
         'upload_time':row['upload_time_iso_8601'],'binary_relative_path':bins[0],
         'binary_size':binary.stat().st_size,'elf_machine':'AArch64','file_count':len(names),
         'purpose':'isolated offline audit only; no product adoption or router install',
         'credentials_used':False,'model_calls':0}
(ROOT/'official-wheel-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
