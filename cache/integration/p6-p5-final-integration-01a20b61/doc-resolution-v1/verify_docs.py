"""Independent byte-level verification of CACHE-only document union candidates."""
from __future__ import annotations
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess

OUT = Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-p5-final-integration-01a20b61/doc-resolution-v1')
BASE = OUT.parent / 'v1'
REPO = Path(r'C:/Users/NSDAA/CRYPTO')

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def git_bytes(spec: str) -> bytes:
    env = os.environ.copy()
    env['GIT_OBJECT_DIRECTORY'] = str(BASE / 'objects')
    env['GIT_ALTERNATE_OBJECT_DIRECTORIES'] = str(REPO / '.git/objects')
    proc = subprocess.run(['git', '-C', str(REPO), 'show', spec], env=env, capture_output=True, check=False)
    assert proc.returncode == 0, proc.stderr.decode('utf-8', 'replace')
    return proc.stdout

def is_subsequence(a: list[bytes], b: list[bytes]) -> bool:
    j = 0
    for line in b:
        if j < len(a) and a[j] == line:
            j += 1
    return j == len(a)

initial = json.loads((OUT/'inputs/INITIAL-MERGE.json').read_bytes())
guard_bytes=(OUT/'SOURCE-GUARD.json').read_bytes()
guard = json.loads(guard_bytes)
rows=[]
for rel, doc in guard['documents'].items():
    candidate=(OUT/'source'/rel).read_bytes()
    assert sha(candidate)==doc['sha256']
    candidate.decode('utf-8', 'strict')
    source_inputs={side:(OUT/'inputs'/side/rel).read_bytes() for side in ('root','p5','stage1','raw-merge')}
    for side,stage in (('root','2'),('p5','3'),('stage1','1')):
        assert source_inputs[side]==git_bytes(initial['conflict_stages'][rel][stage]['oid'])
        assert source_inputs[side]==(BASE/side/rel).read_bytes()
    assert source_inputs['raw-merge']==git_bytes(f"{initial['tentative_tree']}:{rel}")
    assert source_inputs['raw-merge']==(BASE/'raw-merge'/rel).read_bytes()
    assert not any(line.startswith((b'<<<<<<< ',b'>>>>>>> ',b'||||||| ')) or line.rstrip(b'\r\n')==b'=======' for line in candidate.splitlines(keepends=True))
    if rel=='docs/evidence/phase-5/report.md':
        assert candidate==source_inputs['p5']
        rows.append({'path':rel,'sha256':sha(candidate),'exact_P5_report_verified':True,'all_four_immutable_inputs_preserved':True,'union_assertion_not_applicable_by_explicit_authority_choice':True})
        continue
    raw=source_inputs['raw-merge']
    raw_lines=raw.splitlines(keepends=True)
    reconstructed_parts=[]
    covered=[]
    checked=0
    for segment in doc['proof']['nonconflicting_segments']:
        r0,r1=segment['raw_bytes_halfopen']; c0,c1=segment['candidate_bytes_halfopen']
        assert raw[r0:r1]==candidate[c0:c1]
        assert sha(candidate[c0:c1])==segment['sha256']
        covered.append((c0,c1,'raw'))
    for conflict in doc['proof']['conflicts']:
        a0,a1=conflict['raw_lines_0based_halfopen']
        chunk=raw_lines[a0:a1]
        assert chunk[0].startswith(b'<<<<<<< ')
        assert chunk[-1].startswith(b'>>>>>>> ')
        sep=chunk.index(b'=======\n')
        ours=chunk[1:sep];theirs=chunk[sep+1:-1]
        c0,c1=conflict['candidate_bytes_halfopen']
        union=candidate[c0:c1].splitlines(keepends=True)
        assert is_subsequence(ours,union)
        assert is_subsequence(theirs,union)
        assert set(union).issubset(set(ours)|set(theirs))
        oc,tc,uc=Counter(ours),Counter(theirs),Counter(union)
        assert all(n<=max(oc[line],tc[line]) for line,n in uc.items() if line.strip())
        covered.append((c0,c1,'union'))
        checked+=1
    covered.sort()
    position=0
    for start,end,_ in covered:
        assert start==position
        assert end>=start
        position=end
    assert position==len(candidate)
    cc,rc=Counter(candidate.splitlines(keepends=True)),Counter(raw_lines)
    assert all(count<=rc[line] for line,count in cc.items())
    assert set(cc).issubset(set(source_inputs['root'].splitlines(keepends=True))|set(source_inputs['p5'].splitlines(keepends=True)))
    rows.append({'path':rel,'sha256':sha(candidate),'conflicts_checked_independently':checked,'all_nonconflicting_raw_ranges_exact':True,'each_side_hunk_content_is_ordered_subsequence':True,'every_candidate_byte_covered_by_original_or_union_range':True,'no_candidate_line_occurrence_count_exceeds_raw_merge':True,'new_nonblank_exact_duplicates_inside_hunks':0,'authored_document_lines':0,'all_lines_are_original_immutable_head_lines':True,'all_four_immutable_inputs_preserved':True})
result={'format':'p6.p5.docs4.independent-byte-check.v1','status':'STATIC_DOCUMENT_PROOF_GREEN','source_guard_sha256':sha(guard_bytes),'documents':rows,'ordinary_merge_bases':initial['merge_bases'],'not_runtime_tests_review_source0_or_phase_acceptance':True,'P5_phase_status_preserved_without_new_or_normalized_claims':True,'no_actual_source_or_shared_ref_index_writes':True}
(OUT/'INDEPENDENT-BYTE-CHECK.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'status':result['status'],'sha256':sha((OUT/'INDEPENDENT-BYTE-CHECK.json').read_bytes()),'documents':len(rows),'union_conflicts':sum(row.get('conflicts_checked_independently',0) for row in rows)}))
