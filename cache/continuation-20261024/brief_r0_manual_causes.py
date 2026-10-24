from pathlib import Path
import json
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/h4-execution')
d=json.loads((b/'packs/r0-r8-205-all-cef/handoff-runtime-review.json').read_bytes())
for r in d['non_strict_per_row_cause_proposal']:
    print(json.dumps({'id':r['id'],'kind':r['proposed_review_kind'],'cause':r['independent_actual_cause'],'exceptions':r['observed_exception_types'],'collection_difference':r['collection_difference'],'frames':r['required_native_trace_fragments_present']}))
