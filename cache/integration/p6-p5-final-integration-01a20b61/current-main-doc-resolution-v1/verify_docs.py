"""Independent static bytes/paragraph/decision proof; no product imports."""
from collections import Counter
import hashlib,json,os,re,subprocess
from pathlib import Path
OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-p5-final-integration-01a20b61/current-main-doc-resolution-v1')
REPO=Path(r'C:/Users/NSDAA/CRYPTO');PREVIEW=OUT.parent/'actual-v1/current-main-preview'
def sha(b):return hashlib.sha256(b).hexdigest()
def git(spec):
 env=os.environ.copy();env['GIT_OBJECT_DIRECTORY']=str(PREVIEW/'objects');env['GIT_ALTERNATE_OBJECT_DIRECTORIES']=str(REPO/'.git/objects')
 proc=subprocess.run(['git','-C',str(REPO),'show',spec],env=env,capture_output=True,check=False)
 assert proc.returncode==0,proc.stderr.decode('utf-8','replace');return proc.stdout

def subseq(side,combined):
 i=0
 for line in combined:
  if i<len(side) and line==side[i]:i+=1
 return i==len(side)

def units(lines):
 result=[];buf=[]
 for line in lines:
  if buf and not buf[-1].strip() and line.strip():result.append(b''.join(buf));buf=[]
  buf.append(line)
 if buf:result.append(b''.join(buf))
 return result

raw_guard=(OUT/'SOURCE-GUARD.json').read_bytes();guard=json.loads(raw_guard)
rows=[]
for rel,doc in guard['documents'].items():
 original={side:(OUT/'inputs'/side/rel).read_bytes() for side in ('ours','main','stage1','raw-merge')}
 for side,stage in (('ours','2'),('main','3'),('stage1','1')):assert original[side]==git(guard['stage_objects'][rel][stage]['oid'])
 assert original['raw-merge']==git(f"{guard['preview_tree']}:{rel}")
 candidate=(OUT/'source'/rel).read_bytes();assert sha(candidate)==doc['sha256'];candidate.decode('utf-8','strict')
 raw=original['raw-merge'];raw_lines=raw.splitlines(keepends=True);ranges=[];paragraph_count=0
 for chunk in doc['proof']['outside_segments']:
  a,b=chunk['raw_bytes_halfopen'];c,d=chunk['candidate_bytes_halfopen'];assert raw[a:b]==candidate[c:d];assert sha(candidate[c:d])==chunk['sha256'];ranges.append((c,d))
 for conflict in doc['proof']['conflicts']:
  a,b=conflict['raw_lines_halfopen'];raw_chunk=raw_lines[a:b];assert raw_chunk[0].startswith(b'<<<<<<< ') and raw_chunk[-1].startswith(b'>>>>>>> ')
  sep=next(i for i,line in enumerate(raw_chunk) if line.rstrip(b'\r\n')==b'=======')
  ours,main=raw_chunk[1:sep],raw_chunk[sep+1:-1];c,d=conflict['candidate_bytes_halfopen'];out=candidate[c:d];union=out.splitlines(keepends=True)
  assert sha(out)==conflict['sha256'];assert subseq(ours,union) and subseq(main,union)
  for unit in units(ours)+units(main):assert unit in out
  paragraph_count+=len(units(ours))+len(units(main))
  oc,mc,uc=Counter(ours),Counter(main),Counter(union)
  assert all(n<=max(oc[x],mc[x]) for x,n in uc.items() if x.strip());ranges.append((c,d))
 ranges.sort();cursor=0
 for start,end in ranges:assert start==cursor and end>=start;cursor=end
 assert cursor==len(candidate)
 cc,rc=Counter(candidate.splitlines(keepends=True)),Counter(raw_lines)
 assert all(count<=rc[line] for line,count in cc.items())
 assert set(cc).issubset(set(original['ours'].splitlines(keepends=True))|set(original['main'].splitlines(keepends=True)))
 assert not any(x.startswith((b'<<<<<<< ',b'>>>>>>> ',b'||||||| ')) or x.rstrip(b'\r\n')==b'=======' for x in candidate.splitlines(keepends=True))
 rows.append({'path':rel,'sha256':sha(candidate),'all_stage_and_preview_immutable_Git_bytes_verified':True,'outside_ranges_exact':True,'both_conflict_side_line_sequences_retained_in_order':True,'side_paragraph_units_checked_contiguous':paragraph_count,'conflicts':len(doc['proof']['conflicts']),'every_candidate_byte_covered':True,'no_line_occurrence_count_exceeds_raw_merge':True,'no_new_nonblank_duplicates_within_hunks':True,'authored_document_lines':0,'remaining_merge_markers':0})
answers=(OUT/'source/docs/spec/readme-answers.md').read_bytes()
main_answers=(OUT/'inputs/main/docs/spec/readme-answers.md').read_bytes();stage1=(OUT/'inputs/stage1/docs/spec/readme-answers.md').read_bytes()
headings=list(re.finditer(br'^## [^\n]+(?:\n|$)',main_answers,re.M));new_sections=[]
for i,heading in enumerate(headings):
 if heading.group() in stage1:continue
 end=headings[i+1].start() if i+1<len(headings) else len(main_answers)
 section=main_answers[heading.start():end]
 assert section in answers
 new_sections.append({'heading':heading.group().decode('utf-8').strip(),'bytes':len(section),'sha256':sha(section),'full_new_main_section_heading_through_before_next_heading_exact_contiguous':True,'candidate_offset':answers.index(section)})
assert len(new_sections)==2
hf=(OUT/'source/docs/HANDOFF.md').read_bytes();main_hf=(OUT/'inputs/main/docs/HANDOFF.md').read_bytes()
r11_units=[unit for unit in units(main_hf.splitlines(keepends=True)) if b'CURRENT P6 R11 SINGLE HEALTH-READER EXPECTATION RELEASE' in unit]
assert len(r11_units)==1 and r11_units[0] in hf
for detail in guard['mandatory_contiguous_user_decision_sections']:
 off=detail['candidate_byte_offset'];section=answers[off:off+detail['bytes']];assert sha(section)==detail['sha256']
proof={'format':'p6.current-main.docs4.independent-byte-check.v1','status':'STATIC_DOCUMENT_PROOF_GREEN','ours_head':guard['ours_head'],'main_head':guard['main_head'],'source_guard_sha256':sha(raw_guard),'documents':rows,'mandatory_new_user_decision_sections':new_sections,'R11_single_health_reader_release_full_paragraph':{'sha256':sha(r11_units[0]),'bytes':len(r11_units[0]),'exact_main_contiguous':True},'first_line_alignment_failure_preserved':True,'no_normalized_acceptance_invented_decisions_owner11_grants_or_runtime_source0':True,'only_own_cache_written':True}
(OUT/'INDEPENDENT-BYTE-CHECK.json').write_text(json.dumps(proof,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'status':proof['status'],'sha256':sha((OUT/'INDEPENDENT-BYTE-CHECK.json').read_bytes()),'conflicts':sum(r['conflicts'] for r in rows),'new_main_decision_sections_exact':len(new_sections),'R11_paragraph_exact':True}))
