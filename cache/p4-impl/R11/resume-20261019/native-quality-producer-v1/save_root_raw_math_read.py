"""Preserve bounded code-reading findings, explicitly no source/runtime clearance."""
import hashlib
import json
from pathlib import Path

here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
bundle=here/'candidate-bundle-v5-pinned2.json'
p=json.loads(bundle.read_bytes())
assert all(sha(Path(row['candidate']))==row['candidate_sha256'] for row in p['paths'].values())
out=here/'root-v5-raw-math-time-limited-read.json'
assert not out.exists()
out.write_text(json.dumps({
    'status':'LIMITED_SOURCE_READ_NOT_AUTHORITY_RUNTIME_OR_ADOPTION_CLEARANCE',
    'reviewer':'/root','bundle_sha256':sha(bundle),
    'read_scope':'Complete appended domain native raw/history/time/publication validators and complete _NativeFrozenPorts/_evaluate_native_quality math; bridge rawcapture/prepared methods and closed field-access helpers; original _copy_market_value clone and publisher work/input/session consumers. Native authority/CAS source reviewed separately by peer; this is not a complete five-source audit.',
    'findings':[
        'Bridge freezes raw buffers and accepted native history before held original SystemClock bracket. Original _copy_market_value fully revalidates QualityPolicy/BookPolicy rather than trusting exact class alone. New native raw validators check primitive shape/finite fields before M0.',
        'Evaluation is explicitly at monotonic M1. NativeQualityTime retains the full selected-branch-and-usable-set clock plan and whole-bracket observation uncertainty. Observation T=U+offset is not asserted UTC(M1).',
        'Bridge _nq_symbols refuses any session predicate or captured candle series before clock. Supported no-UTC-required paths therefore do not consume context.present_ms=0 or exchange_now_ms=None as a current UTC fallback. Those UTC-dependent source paths remain unavailable and incomplete.',
        'Scratch ports reconstruct independent latency/activity/resume/hysteresis from frozen values and recompute at M1. Calls to stats/rate/ResumeTracker.update here mutate detached mathematical scratch only, not original live windows, source callbacks or accepted history. Provisional/global/final aggregates reuse existing evaluators.',
        'Publication DTO copying and aggregate consistency are structural facts, not native source authority. Winner/history atomicity and original lifecycle completion require the separate controller/callsite proof.'
    ],
    'blocking_status':'v5 runtime RED44/1 wildcard failure retained; v6/v7 late _current descriptor and instance _valid callback before/under CAS are confirmed source blockers. No CLEAR claim until native-only fixed dispatch, negative controls, fresh runtime and independent reviews close.',
    'tests_or_actual_shared_edits_or_modelcalls':False,
    'economic_or_ENTRY_or_fullR11_acceptance':False
},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'clearance':False}))
