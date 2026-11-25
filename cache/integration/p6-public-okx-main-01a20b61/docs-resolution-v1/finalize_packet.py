"""Publish an immutable CACHE-only docs2 artifact packet after sync terminal."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,zipfile
OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-public-okx-main-01a20b61/docs-resolution-v1')
EXPECTED={'docs/HANDOFF.md':'36b6f1f5d820844c10f8bca4eb999c990d0b1a274c36c2974acaa7dc5e860ab7','docs/spec/lessons.md':'c3ef61d8c4be13dd0837a63777c320e31244a0c61dc3db0a7aa16af726f43d90'}
def sha(data):return hashlib.sha256(data).hexdigest()
def meta(path):
 b=path.read_bytes();return {'path':path.relative_to(OUT).as_posix(),'bytes':len(b),'sha256':sha(b)}
def write(path,value):path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
def main():
 assert not (OUT/'MANIFEST.json').exists() and not (OUT/'DOCS2_RESOLUTION.zip').exists()
 for rel,pin in EXPECTED.items():assert sha((OUT/'source'/rel).read_bytes())==pin
 guard=json.loads((OUT/'SOURCE-GUARD.json').read_bytes());proof=json.loads((OUT/'INDEPENDENT-BYTE-CHECK.json').read_bytes());sync=json.loads((OUT/'SYNC.json').read_bytes())
 assert proof['status']=='STATIC_DOCUMENT_PROOF_GREEN' and proof['source_guard_sha256']==sha((OUT/'SOURCE-GUARD.json').read_bytes())
 assert sync['start']['terminal'] and sync['finish']['terminal']
 excluded={'MANIFEST.json','DELIVERY.json','DOCS2_RESOLUTION.zip'}
 files=[meta(p) for p in sorted(OUT.rglob('*')) if p.is_file() and p.name not in excluded]
 manifest={'format':'p6.public-okx.docs2.cache-packet.v1','recorded_utc':datetime.now(timezone.utc).isoformat(),'status':'CACHE_IMPLEMENTATION_COMPLETE_UNADOPTED','ours_head':guard['ours_head'],'main_head':guard['main_head'],'preview_tree':guard['preview_tree'],'scope':list(EXPECTED),'candidates':[meta(OUT/'source'/rel) for rel in EXPECTED],'source_guard':meta(OUT/'SOURCE-GUARD.json'),'independent_byte_check':meta(OUT/'INDEPENDENT-BYTE-CHECK.json'),'ordinary_conflicts_resolved':4,'raw_outside_bytes_both_side_hunk_sequences_and_paragraph_units_preserved':True,'current_helper_R11_HYG_scope_and_original_PR219_entries_exact':True,'existing_contiguity_lesson_section_exact':True,'only_doc_contents_and_public4_metadata_read':True,'bootstrap_contents_or_direct_paths_opened':False,'actual_WT_shared_ref_index_source_or_docs_edits':False,'review_runtime_source0_qualification_phase_or_owner11_grant':False,'artifacts':files}
 write(OUT/'MANIFEST.json',manifest)
 members=files+[meta(OUT/'MANIFEST.json')];archive=OUT/'DOCS2_RESOLUTION.zip'
 with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for row in members:z.write(OUT/row['path'],arcname=row['path'])
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==len(members)
  for row in members:
   b=z.read(row['path']);assert len(b)==row['bytes'] and sha(b)==row['sha256']
 delivery={'format':'p6.public-okx.docs2.cache-delivery.v1','status':manifest['status'],'directory':str(OUT),'ours_head':guard['ours_head'],'main_head':guard['main_head'],'manifest':meta(OUT/'MANIFEST.json'),'archive':{**meta(archive),'unique_members':len(members),'CRC_and_every_member_byte_verified':True},'candidates':manifest['candidates'],'source_guard':manifest['source_guard'],'independent_byte_check':manifest['independent_byte_check'],'sync':meta(OUT/'SYNC.json'),'actual_integration_owner':'parent /root/p6_completion_driver','review_runtime_source0_qualification_phase_or_owner11_grant':False}
 write(OUT/'DELIVERY.json',delivery);print(json.dumps({'delivery':meta(OUT/'DELIVERY.json'),'manifest':delivery['manifest'],'archive':delivery['archive'],'source_guard':delivery['source_guard'],'independent_byte_check':delivery['independent_byte_check']}))
if __name__=='__main__':main()
