"""CACHE-only public-OKX current-main docs2 ordinary conflict union."""
from __future__ import annotations
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher, unified_diff
import hashlib,json,os,re,subprocess
from pathlib import Path
REPO=Path(r'C:/Users/NSDAA/CRYPTO')
PREVIEW=REPO/'.cache/integration/p6-public-okx-main-01a20b61/v1'
OUT=PREVIEW.parent/'docs-resolution-v1'
OURS='a7300bcf79398162ae9bd8bac1044736d1ebcb3c'
MAIN='f577ed11676b3ce868de061262b755958f4b6b98'
PATHS=('docs/HANDOFF.md','docs/spec/lessons.md')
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

def complete_entries(lines:list[bytes])->list[bytes]:
 entries=[];buf=[]
 for line in lines:
  if buf and ((not buf[-1].strip() and line.strip()) or line.startswith((b'- ',b'| '))):entries.append(b''.join(buf));buf=[]
  buf.append(line)
 if buf:entries.append(b''.join(buf))
 return entries

def main()->None:
 assert not (OUT/'MANIFEST.json').exists(),'published packet immutable'
 preview_raw=(PREVIEW/'PREVIEW.json').read_bytes();preview=json.loads(preview_raw)
 assert preview['root_head']==OURS and preview['main_head']==MAIN and tuple(preview['conflicts'])==PATHS
 assert preview['actual_WT_source_write'] is False
 stdout_raw=(PREVIEW/'merge-tree.stdout.txt').read_bytes();parsed={}
 for line in stdout_raw.decode('utf-8').splitlines():
  m=re.fullmatch(r'(100644) ([0-9a-f]{40}) ([123])\t(.+)',line)
  if m:
   mode,blob,stage,rel=m.groups();parsed.setdefault(rel,{})[stage]={'mode':mode,'oid':blob}
 assert parsed==preview['conflicts']
 save(OUT/'inputs/PREVIEW.json',preview_raw);save(OUT/'inputs/merge-tree.stdout.txt',stdout_raw)
 documents={};inputs={};diffs={k:[] for k in ('OURS','MAIN','STAGE1','RAW-MERGE')}
 for rel in PATHS:
  original={side:git('show',parsed[rel][stage]['oid']) for side,stage in (('ours','2'),('main','3'),('stage1','1'))}
  assert original['ours']==git('show',f'{OURS}:{rel}') and original['main']==git('show',f'{MAIN}:{rel}')
  original['raw-merge']=git('show',f"{preview['preview_tree']}:{rel}")
  inputs[rel]={}
  for side,data in original.items():
   data.decode('utf-8','strict');save(OUT/'inputs'/side/rel,data)
   inputs[rel][side]={'bytes':len(data),'sha256':sha(data),'git_blob_oid':oid(data),'exact_stage_or_preview_Git_bytes':True}
  candidate,proof=resolve(original['raw-merge'])
  assert set(candidate.splitlines(keepends=True)).issubset(set(original['ours'].splitlines(keepends=True))|set(original['main'].splitlines(keepends=True)))
  save(OUT/'source'/rel,candidate)
  for label,side in (('OURS','ours'),('MAIN','main'),('STAGE1','stage1'),('RAW-MERGE','raw-merge')):
   diff=''.join(unified_diff(original[side].decode('utf-8').splitlines(keepends=True),candidate.decode('utf-8').splitlines(keepends=True),fromfile=f'{label}/{rel}',tofile=f'candidate/{rel}')).encode('utf-8')
   save(OUT/'diffs'/label/(rel+'.diff'),diff);diffs[label].append(diff)
  counters={k:Counter(v.splitlines(keepends=True)) for k,v in original.items()}
  proof['historical_repeated_nonblank_lines']=[{'line_sha256':sha(line),'candidate_count':count,'ours_count':counters['ours'][line],'main_count':counters['main'][line],'raw_count':counters['raw-merge'][line],'not_authored_or_normalized':True} for line,count in Counter(candidate.splitlines(keepends=True)).items() if line.strip() and count>1]
  documents[rel]={'bytes':len(candidate),'sha256':sha(candidate),'git_blob_oid':oid(candidate),'lines':len(candidate.splitlines()),'proof':proof}
 for label,parts in diffs.items():save(OUT/f'FROM-{label}.diff',b''.join(parts))
 protected=[]
 for rel in PATHS:
  candidate=(OUT/'source'/rel).read_bytes()
  for side,markers in (('ours',(b'p6 default bootstrap helper return',b'p6 r11 health-reader test return adopted',b'hyg',b'owner11',b'unadopted',b'statusscope')),('main',(b'pr219',b'okx',b'public response metadata'))):
   content=(OUT/'inputs'/side/rel).read_bytes()
   for entry in complete_entries(content.splitlines(keepends=True)):
    if not any(marker in entry.lower() for marker in markers):continue
    if entry.startswith((b'- ',b'## ')):
     assert entry in candidate,{'protected_complete_entry_lost':sha(entry),'path':rel,'side':side}
     protected.append({'path':rel,'side':side,'kind':'complete top-level Markdown entry or paragraph','sha256':sha(entry),'bytes':len(entry),'exact_contiguous':True})
    else:
     for line in entry.splitlines(keepends=True):
      if any(marker in line.lower() for marker in markers):
       assert line in candidate.splitlines(keepends=True)
       protected.append({'path':rel,'side':side,'kind':'table or non-entry line','sha256':sha(line),'bytes':len(line),'exact_contiguous':True})
 public4=[]
 for rel in preview['public4']:
  main_oid=git('rev-parse',f'{MAIN}:{rel}').decode().strip();tree_oid=git('rev-parse',f"{preview['preview_tree']}:{rel}").decode().strip();qualified_oid=git('rev-parse',f"{preview['qualified_PR219_source']}:{rel}").decode().strip()
  assert main_oid==tree_oid==qualified_oid
  public4.append({'path':rel,'main_preview_qualified_oid':main_oid,'metadata_only_no_file_content_open':True,'automatic_merge_exact_qualified_main':True})
 guard={'format':'p6.public-okx.docs2.cache-resolution.v1','status':'CACHE_IMPLEMENTATION_COMPLETE_UNADOPTED','recorded_utc':datetime.now(timezone.utc).isoformat(),'ours_head':OURS,'main_head':MAIN,'preview_tree':preview['preview_tree'],'stage_objects':parsed,'scope':list(PATHS),'inputs':inputs,'documents':documents,'protected_ours_helper_R11_HYG_scope_and_main_public_entries':protected,'public4_readonly_Git_metadata':public4,'protected_entry_measurement_uses_Markdown_item_boundaries_not_adjacent_list_group':True,'no_bootstrap_file_content_or_direct_path_open':True,'metadata_only_bootstrap_names_may_exist_in_preview_or_docs':True,'only_own_cache_writes':str(OUT),'actual_WT_source_ref_index_docs_or_guard_edits':False,'new_owner11_grant_decision_acceptance_review_runtime_or_phase_claim':False,'PR219_public_deployment_status_remains_original_scope_not_P6_acceptance':True}
 write_json(OUT/'SOURCE-GUARD.json',guard)
 summary={'status':guard['status'],'candidates':{rel:{key:doc[key] for key in ('bytes','sha256','lines')} for rel,doc in documents.items()},'conflict_counts':{rel:len(doc['proof']['conflicts']) for rel,doc in documents.items()},'protected_entries':len(protected),'source_guard_sha256':sha((OUT/'SOURCE-GUARD.json').read_bytes())}
 write_json(OUT/'DRAFT-DELIVERY.json',summary);print(json.dumps(summary))

if __name__=='__main__':main()
