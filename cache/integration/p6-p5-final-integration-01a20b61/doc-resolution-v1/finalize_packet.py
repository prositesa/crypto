"""Finalize an immutable CACHE document-resolution packet after sync receipt."""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-p5-final-integration-01a20b61/doc-resolution-v1')
EXPECTED={
 'docs/HANDOFF.md':'da0c7d0b83a21524c2cd1d69ad29ad64877a1d48ad2e174d68f88a5fd1bf52a1',
 'docs/spec/lessons.md':'edf49b786a7d66c70e25ca0d2a128d567fd89005d2d3ee3c8537477b540005ae',
 'docs/spec/mistakes-ledger.md':'73206541ad0f38314fee37bea2a0109892f0a478aca2f0472d79936f627c161c',
 'docs/evidence/phase-5/report.md':'9d104d690afa27120e093904688776d266a8db07d2b563acef031fd23c5e5f97',
}

def sha(data:bytes)->str:return hashlib.sha256(data).hexdigest()
def write_json(path:Path,value:object)->None:path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
def meta(path:Path)->dict[str,object]:
 data=path.read_bytes();return {'path':path.relative_to(OUT).as_posix(),'bytes':len(data),'sha256':sha(data)}

def main()->None:
 assert not (OUT/'MANIFEST.json').exists()
 assert not (OUT/'DOCS4_RESOLUTION.zip').exists()
 for rel,expected in EXPECTED.items():assert sha((OUT/'source'/rel).read_bytes())==expected
 guard=(OUT/'SOURCE-GUARD.json').read_bytes()
 proof=json.loads((OUT/'INDEPENDENT-BYTE-CHECK.json').read_bytes())
 assert proof['status']=='STATIC_DOCUMENT_PROOF_GREEN'
 assert proof['source_guard_sha256']==sha(guard)
 sync=json.loads((OUT/'SYNC.json').read_bytes())
 assert sync['start']['terminal'] and sync['finish']['terminal']
 excluded={'MANIFEST.json','DELIVERY.json','DOCS4_RESOLUTION.zip'}
 artifacts=[meta(p) for p in sorted(OUT.rglob('*')) if p.is_file() and p.name not in excluded]
 manifest={
  'format':'p6.p5.docs4.cache-resolution-packet.v1',
  'recorded_utc':datetime.now(timezone.utc).isoformat(),
  'status':'CACHE_IMPLEMENTATION_COMPLETE_UNADOPTED',
  'root_head':'dae78cd9de2721fbb19f8254dccdc2fd3ca72bf2',
  'p5_head':'a8363197b0413a85308f29fd3a2d3c550752affa',
  'candidates':[meta(OUT/'source'/rel) for rel in EXPECTED],
  'source_guard':meta(OUT/'SOURCE-GUARD.json'),
  'independent_byte_check':meta(OUT/'INDEPENDENT-BYTE-CHECK.json'),
  'union_conflicts':12,
  'authored_document_lines':0,
  'P5_report_exact_current_authority':True,
  'raw_nonconflicting_bytes_and_each_side_hunk_content_retained':True,
  'all_original_inputs_preserved_in_packet':True,
  'no_actual_WT_shared_ref_index_module_guard_or_owner11_edits':True,
  'no_runtime_tests_review_source0_phase_or_qualification_grant':True,
  'artifacts':artifacts,
 }
 write_json(OUT/'MANIFEST.json',manifest)
 archive=OUT/'DOCS4_RESOLUTION.zip'
 members=artifacts+[meta(OUT/'MANIFEST.json')]
 with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for row in members:z.write(OUT/row['path'],arcname=row['path'])
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  names=z.namelist();assert len(names)==len(set(names))==len(members)
  for row in members:
   data=z.read(row['path']);assert len(data)==row['bytes'] and sha(data)==row['sha256']
 delivery={
  'format':'p6.p5.docs4.cache-resolution-delivery.v1',
  'status':manifest['status'],
  'root_head':manifest['root_head'], 'p5_head':manifest['p5_head'],
  'directory':str(OUT),
  'manifest':meta(OUT/'MANIFEST.json'),
  'archive':{**meta(archive),'unique_members':len(members),'CRC_and_every_member_byte_verified':True},
  'candidates':manifest['candidates'],
  'source_guard':manifest['source_guard'],
  'independent_byte_check':manifest['independent_byte_check'],
  'sync':meta(OUT/'SYNC.json'),
  'actual_adoption_and_current_claim_result_owner':'parent /root/p6_completion_driver',
  'runtime_tests_review_source0_qualification_phase_grant':False,
 }
 write_json(OUT/'DELIVERY.json',delivery)
 print(json.dumps({'delivery':meta(OUT/'DELIVERY.json'),'manifest':delivery['manifest'],'archive':delivery['archive'],'source_guard':delivery['source_guard'],'independent_byte_check':delivery['independent_byte_check']},ensure_ascii=False))

if __name__=='__main__':main()
