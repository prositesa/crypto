"""Independent document-only static byte and complete-entry verification."""
from pathlib import Path
from collections import Counter
import json,os,subprocess,hashlib,re
OUT=Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-public-okx-main-01a20b61/docs-resolution-v1');REPO=Path(r'C:/Users/NSDAA/CRYPTO');PREVIEW=OUT.parent/'v1'
def sha(data):return hashlib.sha256(data).hexdigest()
def git(spec):
 env=os.environ.copy();env['GIT_OBJECT_DIRECTORY']=str(PREVIEW/'objects');env['GIT_ALTERNATE_OBJECT_DIRECTORIES']=str(REPO/'.git/objects')
 result=subprocess.run(['git','-C',str(REPO),'show',spec],env=env,capture_output=True,check=False);assert result.returncode==0,result.stderr.decode('utf-8','replace');return result.stdout

def units(lines):
 result=[];current=[]
 for line in lines:
  if current and not current[-1].strip() and line.strip():result.append(b''.join(current));current=[]
  current.append(line)
 if current:result.append(b''.join(current))
 return result

def subsequence(a,b):
 i=0
 for item in b:
  if i<len(a) and item==a[i]:i+=1
 return i==len(a)

guard_raw=(OUT/'SOURCE-GUARD.json').read_bytes();guard=json.loads(guard_raw);rows=[]
for rel,doc in guard['documents'].items():
 data={side:(OUT/'inputs'/side/rel).read_bytes() for side in ('ours','main','stage1','raw-merge')}
 for side,stage in (('ours','2'),('main','3'),('stage1','1')):assert data[side]==git(guard['stage_objects'][rel][stage]['oid'])
 assert data['raw-merge']==git(f"{guard['preview_tree']}:{rel}")
 candidate=(OUT/'source'/rel).read_bytes();assert sha(candidate)==doc['sha256'];candidate.decode('utf-8','strict')
 raw=data['raw-merge'];raw_lines=raw.splitlines(keepends=True);coverage=[];paragraphs=0
 for segment in doc['proof']['outside_segments']:
  a,b=segment['raw_bytes_halfopen'];c,d=segment['candidate_bytes_halfopen'];assert raw[a:b]==candidate[c:d];coverage.append((c,d))
 for hunk in doc['proof']['conflicts']:
  a,b=hunk['raw_lines_halfopen'];lines=raw_lines[a:b];assert lines[0].startswith(b'<<<<<<< ') and lines[-1].startswith(b'>>>>>>> ')
  divider=next(i for i,line in enumerate(lines) if line.rstrip(b'\r\n')==b'=======');ours,main=lines[1:divider],lines[divider+1:-1];c,d=hunk['candidate_bytes_halfopen'];chunk=candidate[c:d];out=chunk.splitlines(keepends=True)
  assert sha(chunk)==hunk['sha256'];assert subsequence(ours,out) and subsequence(main,out)
  for paragraph in units(ours)+units(main):assert paragraph in chunk
  paragraphs+=len(units(ours))+len(units(main));a_counts,b_counts,out_counts=Counter(ours),Counter(main),Counter(out)
  assert all(n<=max(a_counts[line],b_counts[line]) for line,n in out_counts.items() if line.strip());coverage.append((c,d))
 cursor=0
 for a,b in sorted(coverage):assert a==cursor and b>=a;cursor=b
 assert cursor==len(candidate)
 c_counts,r_counts=Counter(candidate.splitlines(keepends=True)),Counter(raw_lines)
 assert all(n<=r_counts[line] for line,n in c_counts.items())
 assert set(c_counts).issubset(set(data['ours'].splitlines(keepends=True))|set(data['main'].splitlines(keepends=True)))
 assert not any(line.startswith((b'<<<<<<< ',b'>>>>>>> ',b'||||||| ')) or line.rstrip(b'\r\n')==b'=======' for line in candidate.splitlines(keepends=True))
 first=(OUT/'first-attempt-overwide-entry-proof/source'/rel).read_bytes();assert first==candidate
 rows.append({'path':rel,'sha256':sha(candidate),'all_stage_and_preview_Git_doc_bytes_verified':True,'outside_raw_bytes_exact':True,'side_hunk_lines_retained_in_order':True,'paragraph_units_checked_contiguous':paragraphs,'conflicts':len(doc['proof']['conflicts']),'all_candidate_bytes_covered':True,'no_new_line_or_normalized_acceptance_authored':True,'candidate_bytes_unchanged_from_first_generation':True,'remaining_merge_markers':0})
protected=[]
for entry in guard['protected_ours_helper_R11_HYG_scope_and_main_public_entries']:
 source=(OUT/'inputs'/entry['side']/entry['path']).read_bytes();candidate=(OUT/'source'/entry['path']).read_bytes()
 # Locate the exact protected byte sequence by its source hash without relying on
 # the generator's grouping. Try every line-aligned source span of this length.
 offsets=[0]
 for line in source.splitlines(keepends=True):offsets.append(offsets[-1]+len(line))
 found=[]
 for offset in offsets:
  span=source[offset:offset+entry['bytes']]
  if len(span)==entry['bytes'] and sha(span)==entry['sha256']:found.append(span)
 assert found and all(span in candidate for span in found)
 protected.append({'path':entry['path'],'side':entry['side'],'sha256':entry['sha256'],'bytes':entry['bytes'],'exact_source_entry_contiguous':True})
ours_lessons=(OUT/'inputs/ours/docs/spec/lessons.md').read_bytes();lessons=(OUT/'source/docs/spec/lessons.md').read_bytes()
marker=b'## A conflict union must preserve complete decision blocks (2026-11-25)';start=ours_lessons.index(marker);next_heading=re.search(br'^## ',ours_lessons[start+len(marker):],re.M);end=start+len(marker)+next_heading.start() if next_heading else len(ours_lessons);section=ours_lessons[start:end];assert section in lessons
hf=(OUT/'source/docs/HANDOFF.md').read_bytes();ours_hf=(OUT/'inputs/ours/docs/HANDOFF.md').read_bytes();required=[]
for marker,pin in ((b'- **P6 R11 HEALTH-READER TEST RETURN ADOPTED',b'test8c7'),(b'- **P6 DEFAULT BOOTSTRAP HELPER RETURN',b'afterff1ad9d3')):
 line=next(line for line in ours_hf.splitlines(keepends=True) if line.startswith(marker));assert pin in line and line in hf
 required.append({'marker':marker.decode(),'source_pin':pin.decode(),'sha256':sha(line),'exact_whole_entry_retained':True})
proof={'format':'p6.public-okx.docs2.independent-byte-check.v1','status':'STATIC_DOCUMENT_PROOF_GREEN','ours_head':guard['ours_head'],'main_head':guard['main_head'],'source_guard_sha256':sha(guard_raw),'documents':rows,'protected_complete_entries_or_scope_rows':protected,'required_current_R11_and_helper_entries':required,'existing_complete_decision_block_lesson':{'sha256':sha(section),'bytes':len(section),'exact_Root_section_contiguous':True},'only_doc_contents_and_public4_Git_metadata_read':True,'no_bootstrap_content_or_direct_path_read':True,'no_actual_source_or_shared_WT_index_ref_changes':True,'PR219_deployment_remains_public_component_status_not_P6_pass':True,'no_review_runtime_source0_phase_or_owner11_grant':True}
(OUT/'INDEPENDENT-BYTE-CHECK.json').write_text(json.dumps(proof,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'status':proof['status'],'sha256':sha((OUT/'INDEPENDENT-BYTE-CHECK.json').read_bytes()),'conflicts':sum(row['conflicts'] for row in rows),'protected_entries':len(protected),'complete_decision_lesson_contiguous':True}))
