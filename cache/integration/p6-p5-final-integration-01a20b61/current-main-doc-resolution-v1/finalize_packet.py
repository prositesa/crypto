"""Finalize an immutable CACHE document-resolution packet after sync receipt."""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-p5-final-integration-01a20b61/current-main-doc-resolution-v1')
EXPECTED={
 'docs/HANDOFF.md':'8538b2317a571b152d7cdd3da3256614b7bad09646cb91bc1692bdbbe53f84b3',
 'docs/spec/lessons.md':'a2006c8368c7323d963b037479620599d11a643aadddd1b19c2a5655bb2b5022',
 'docs/spec/mistakes-ledger.md':'c27f3933a3a104506eb0487249bbf5094b8076c38b8584878f4d05920579c0a9',
 'docs/spec/readme-answers.md':'2e314da0bcfc206debded482497196da7203087445a0935e098206f7943b8293',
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
  'format':'p6.current-main.docs4.cache-resolution-packet.v1',
  'recorded_utc':datetime.now(timezone.utc).isoformat(),
  'status':'CACHE_IMPLEMENTATION_COMPLETE_UNADOPTED',
  'ours_head':'5a9cec63fcb1e350f2da8f4b7c16cbc987d63a44',
  'main_head':'ccf08ed81bc201191ff03377b89ea63e86254cf2',
  'candidates':[meta(OUT/'source'/rel) for rel in EXPECTED],
  'source_guard':meta(OUT/'SOURCE-GUARD.json'),
  'independent_byte_check':meta(OUT/'INDEPENDENT-BYTE-CHECK.json'),
  'union_conflicts':9,
  'authored_document_lines':0,
  'new_main_user_decision_sections_and_R11_paragraph_exact_contiguous':True,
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
  'format':'p6.current-main.docs4.cache-resolution-delivery.v1',
  'status':manifest['status'],
  'ours_head':manifest['ours_head'], 'main_head':manifest['main_head'],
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
