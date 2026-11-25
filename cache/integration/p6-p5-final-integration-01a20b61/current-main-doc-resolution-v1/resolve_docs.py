"""CACHE-only ordinary current-main docs4 conflict implementation."""
from __future__ import annotations
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher, unified_diff
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

REPO=Path(r'C:/Users/NSDAA/CRYPTO')
INTEGRATION=REPO/'.cache/integration/p6-p5-final-integration-01a20b61'
PREVIEW=INTEGRATION/'actual-v1/current-main-preview'
OUT=INTEGRATION/'current-main-doc-resolution-v1'
OURS='5a9cec63fcb1e350f2da8f4b7c16cbc987d63a44'
MAIN='ccf08ed81bc201191ff03377b89ea63e86254cf2'
PATHS=('docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md','docs/spec/readme-answers.md')

def sha(data:bytes)->str:return hashlib.sha256(data).hexdigest()
def oid(data:bytes)->str:return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def save(path:Path,data:bytes)->None:
 path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
def write_json(path:Path,value:object)->None:save(path,(json.dumps(value,indent=2,ensure_ascii=False)+'\n').encode('utf-8'))
def git(*args:str)->bytes:
 env=os.environ.copy();env['GIT_OBJECT_DIRECTORY']=str(PREVIEW/'objects');env['GIT_ALTERNATE_OBJECT_DIRECTORIES']=str(REPO/'.git/objects')
 p=subprocess.run(['git','-C',str(REPO),*args],env=env,capture_output=True,check=False)
 if p.returncode:raise RuntimeError({'git':args,'exit':p.returncode,'stderr':p.stderr.decode('utf-8','replace')})
 return p.stdout

def positions(side:list[bytes],union:list[bytes])->list[int]:
 found=[];i=0
 for line in side:
  while i<len(union) and union[i]!=line:i+=1
  assert i<len(union),'side content lost'
  found.append(i);i+=1
 return found

def paragraph_units(lines:list[bytes])->list[bytes]:
 units=[];buf=[]
 for line in lines:
  if buf and not buf[-1].strip() and line.strip():units.append(b''.join(buf));buf=[]
  buf.append(line)
 if buf:units.append(b''.join(buf))
 return units

def resolve(raw:bytes)->tuple[bytes,dict[str,object]]:
 lines=raw.splitlines(keepends=True);offsets=[0]
 for line in lines:offsets.append(offsets[-1]+len(line))
 output=[];chunks=[];conflicts=[];i=0;nbytes=0
 while i<len(lines):
  start=i
  if not lines[i].startswith(b'<<<<<<< '):
   while i<len(lines) and not lines[i].startswith(b'<<<<<<< '):
    assert lines[i].rstrip(b'\r\n')!=b'======='
    assert not lines[i].startswith((b'>>>>>>> ',b'||||||| '));i+=1
   data=b''.join(lines[start:i]);output.extend(lines[start:i])
   chunks.append({'raw_lines_halfopen':[start,i],'raw_bytes_halfopen':[offsets[start],offsets[i]],'candidate_bytes_halfopen':[nbytes,nbytes+len(data)],'bytes':len(data),'sha256':sha(data)})
   nbytes+=len(data);continue
  sep=next(j for j in range(i+1,len(lines)) if lines[j].rstrip(b'\r\n')==b'=======')
  end=next(j for j in range(sep+1,len(lines)) if lines[j].startswith(b'>>>>>>> '))
  ours=lines[i+1:sep];main=lines[sep+1:end]
  assert not any(x.startswith((b'<<<<<<< ',b'>>>>>>> ',b'||||||| ')) for x in (*ours,*main))
  ours_units=paragraph_units(ours);main_units=paragraph_units(main)
  merged_units=[];alignment=[]
  for tag,a,b,c,d in SequenceMatcher(None,ours_units,main_units,autojunk=False).get_opcodes():
   old=len(merged_units)
   if tag=='equal':merged_units.extend(ours_units[a:b])
   else:merged_units.extend(ours_units[a:b]);merged_units.extend(main_units[c:d])
   alignment.append({'operation':tag,'ours_paragraph_units':[a,b],'main_paragraph_units':[c,d],'union_paragraph_units':[old,len(merged_units)]})
  union=b''.join(merged_units).splitlines(keepends=True)
  positions(ours_units,merged_units);positions(main_units,merged_units)
  oc,mc,uc=Counter(ours),Counter(main),Counter(union)
  assert all(count<=max(oc[x],mc[x]) for x,count in uc.items() if x.strip()),'new exact nonblank duplicate within hunk'
  data=b''.join(union)
  conflicts.append({'index':len(conflicts)+1,'raw_lines_halfopen':[i,end+1],'candidate_bytes_halfopen':[nbytes,nbytes+len(data)],'sha256':sha(data),'ours':{'lines':len(ours),'sha256':sha(b''.join(ours)),'positions_in_union':positions(ours,union)},'main':{'lines':len(main),'sha256':sha(b''.join(main)),'positions_in_union':positions(main,union)},'alignment':alignment,'both_side_sequences_retained_verbatim_in_order':True,'both_side_paragraph_units_retained_contiguously_in_order':True,'unit_method':'verbatim paragraph plus trailing blank separators','new_nonblank_exact_line_duplicates_inside_hunk':0})
  output.extend(union);nbytes+=len(data);i=end+1
 candidate=b''.join(output)
 for chunk in chunks:
  a,b=chunk['raw_bytes_halfopen'];c,d=chunk['candidate_bytes_halfopen'];assert raw[a:b]==candidate[c:d]
 assert not any(x.startswith((b'<<<<<<< ',b'>>>>>>> ',b'||||||| ')) or x.rstrip(b'\r\n')==b'=======' for x in candidate.splitlines(keepends=True))
 assert all(count<=Counter(lines)[line] for line,count in Counter(candidate.splitlines(keepends=True)).items())
 return candidate,{'method':'ordinary raw conflict-hunk paragraph union; paragraph and trailing separators stay contiguous; exact equal units once, unmatched ours then main; no authored lines','outside_segments':chunks,'conflicts':conflicts,'outside_raw_bytes_exact':True,'every_side_hunk_sequence_retained':True,'all_candidate_line_counts_at_most_raw_merge':True,'remaining_conflict_markers':0,'authored_lines':0}

def main()->None:
 assert not (OUT/'MANIFEST.json').exists(),'published packet immutable'
 preview_data=(PREVIEW/'PREVIEW.json').read_bytes();preview=json.loads(preview_data)
 assert preview['head']==OURS and preview['current_main']==MAIN and tuple(preview['conflicts'])==PATHS
 assert preview['actual_source_write'] is False and preview['foreign_source_conflicts']==[]
 stdout_data=(PREVIEW/'stdout.txt').read_bytes()
 stages={}
 for line in stdout_data.decode('utf-8').splitlines():
  match=re.fullmatch(r'(100644) ([0-9a-f]{40}) ([123])\t(.+)',line)
  if match:
   mode,blob,stage,rel=match.groups();stages.setdefault(rel,{})[stage]={'mode':mode,'oid':blob}
 assert set(stages)==set(PATHS) and all(set(v)=={'1','2','3'} for v in stages.values())
 save(OUT/'inputs/PREVIEW.json',preview_data);save(OUT/'inputs/merge-tree.stdout.txt',stdout_data)
 input_meta={};documents={};diffs={name:[] for name in ('OURS','MAIN','STAGE1','RAW-MERGE')}
 for rel in PATHS:
  content={side:git('show',stages[rel][stage]['oid']) for side,stage in (('ours','2'),('main','3'),('stage1','1'))}
  assert content['ours']==git('show',f'{OURS}:{rel}') and content['main']==git('show',f'{MAIN}:{rel}')
  content['raw-merge']=git('show',f"{preview['preview_tree']}:{rel}")
  input_meta[rel]={}
  for side,data in content.items():
   data.decode('utf-8','strict');save(OUT/'inputs'/side/rel,data)
   input_meta[rel][side]={'bytes':len(data),'sha256':sha(data),'git_blob_oid':oid(data),'bytes_read_from_exact_immutable_Git_object':True}
  candidate,proof=resolve(content['raw-merge'])
  candidate_lines=candidate.splitlines(keepends=True)
  assert set(candidate_lines).issubset(set(content['ours'].splitlines(keepends=True))|set(content['main'].splitlines(keepends=True)))
  save(OUT/'source'/rel,candidate)
  for label,side in (('OURS','ours'),('MAIN','main'),('STAGE1','stage1'),('RAW-MERGE','raw-merge')):
   diff=''.join(unified_diff(content[side].decode('utf-8').splitlines(keepends=True),candidate.decode('utf-8').splitlines(keepends=True),fromfile=f'{label}/{rel}',tofile=f'candidate/{rel}')).encode('utf-8')
   save(OUT/'diffs'/label/(rel+'.diff'),diff);diffs[label].append(diff)
  counters={side:Counter(data.splitlines(keepends=True)) for side,data in content.items()};cc=Counter(candidate_lines)
  proof['historical_exact_repeated_nonblank_lines']=[{'line_sha256':sha(line),'preview':line.decode('utf-8').strip()[:160],'candidate_count':count,'ours_count':counters['ours'][line],'main_count':counters['main'][line],'raw_merge_count':counters['raw-merge'][line],'not_authored_or_normalized':True} for line,count in cc.items() if count>1 and line.strip()]
  proof['all_candidate_lines_from_immutable_heads']=True
  documents[rel]={'bytes':len(candidate),'sha256':sha(candidate),'git_blob_oid':oid(candidate),'lines':len(candidate_lines),'proof':proof}
 public7=[]
 for rel in preview['public7_exactMain']:
  main_oid=git('rev-parse',f'{MAIN}:{rel}').decode().strip();tree_oid=git('rev-parse',f"{preview['preview_tree']}:{rel}").decode().strip();assert main_oid==tree_oid
  public7.append({'path':rel,'main_and_preview_blob_oid':main_oid,'automatic_ordinary_merge_exact_main':True,'read_only_source_fact':True})
 for label,parts in diffs.items():save(OUT/f'FROM-{label}.diff',b''.join(parts))
 hf=(OUT/'source/docs/HANDOFF.md').read_bytes()
 hf_main=(OUT/'inputs/main/docs/HANDOFF.md').read_bytes()
 hf_ours=(OUT/'inputs/ours/docs/HANDOFF.md').read_bytes()
 r11=[line for line in hf_main.splitlines(keepends=True) if b'CURRENT P6 R11 SINGLE HEALTH-READER EXPECTATION RELEASE' in line]
 assert len(r11)==1 and r11[0] in hf.splitlines(keepends=True)
 answers=(OUT/'source/docs/spec/readme-answers.md').read_bytes()
 answer_main=(OUT/'inputs/main/docs/spec/readme-answers.md').read_bytes()
 marker=b'## LIQUIDATIONS-FOUR-VENUES-20261125'
 assert marker in answer_main
 decision=answer_main[answer_main.index(marker):]
 assert decision in answers
 decision_sections=[]
 for decision_marker in (marker,b'## HISTORY-DAILY-FULLSPEED-20261125'):
  start=answer_main.index(decision_marker)
  next_heading=answer_main.find(b'\n## ',start+len(decision_marker))
  section=answer_main[start:next_heading+1] if next_heading>=0 else answer_main[start:]
  assert section in answers
  decision_sections.append({'marker':decision_marker.decode(),'sha256':sha(section),'bytes':len(section),'heading_to_body_before_next_heading_contiguous':True,'candidate_byte_offset':answers.index(section)})
 guard={'format':'p6.current-main.docs4.cache-resolution.v1','recorded_utc':datetime.now(timezone.utc).isoformat(),'status':'CACHE_IMPLEMENTATION_COMPLETE_UNADOPTED','ours_head':OURS,'main_head':MAIN,'preview_tree':preview['preview_tree'],'stage_objects':stages,'scope':list(PATHS),'input_metadata':input_meta,'documents':documents,'public7_readonly_automatic_source_fact':public7,'R11_single_health_reader_release_line_exact_main':{'sha256':sha(r11[0]),'bytes':len(r11[0]),'retained':True},'incoming_user_decision_block_exact_main':{'marker':marker.decode(),'bytes':len(decision),'sha256':sha(decision),'retained_contiguously':True},'mandatory_contiguous_user_decision_sections':decision_sections,'new_ownership_decisions_acceptance_or_qualification_authored':False,'owner11_grant_authored':False,'actual_WT_index_ref_source_module_guard_or_docs_writes':False,'only_own_cache_written':str(OUT),'runtime_tests_review_source0_or_phase_grant':False,'historical_distinct_rows_and_exact_moved_rows_preserved_not_normalized':True}
 write_json(OUT/'SOURCE-GUARD.json',guard)
 summary={'status':guard['status'],'candidates':{rel:{k:d[k] for k in ('bytes','sha256','lines')} for rel,d in documents.items()},'conflict_counts':{rel:len(d['proof']['conflicts']) for rel,d in documents.items()},'source_guard_sha256':sha((OUT/'SOURCE-GUARD.json').read_bytes()),'R11_release_exact_main_retained':True,'liquidations_user_decision_exact_main_retained':True}
 write_json(OUT/'DRAFT-DELIVERY.json',summary);print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
