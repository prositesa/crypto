"""Record completed focused union and whole claim in existing SAME2 before sync."""
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
child = H / 'hash-import-policy-repair-v1'
assert sha(child / 'actual-scope167-and-union-completed-root-v1.json') == 'ccf5a1845422b9ac44815c4ea915c5f69f35041f6995d77b904c0268208e6238'
assert sha(child / 'actual-scope-independent-completed-peer-r11-v1.json') == 'a6a6a6778c39962d3726be5ce96e738b324f4560c9f50cfc37c93b5057fa5fbf'
assert all(sha(ROOT / n) == d for n, d in read(H / 'source-static-packet-v4.json')['candidate_pins'].items())
assert sha(ROOT / 'tests/unit/binance_read/test_scope_law.py') == 'ae9f1204917e1c5e99e2409ba5bd7240eecb7639e226baec58b34be875dd2d72'
out = H / 'scope167-checkpoint-and-whole-claim-root-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_SCOPE167_DUAL_CLOSED_FIXED_TEST_CHECKPOINT_AND_NORMAL_WHOLE_CLAIM', 'root_scope_union_sha256': sha(child / 'actual-scope167-and-union-completed-root-v1.json'), 'peer_scope_union_sha256': sha(child / 'actual-scope-independent-completed-peer-r11-v1.json'), 'candidate9_unchanged': True, 'actual_policy_test_sha256': sha(ROOT / 'tests/unit/binance_read/test_scope_law.py'), 'next_label': 'R11-FUNDING-KNOWLEDGE-CANONICAL', 'whole_source_files': 982, 'whole_inventory': 983, 'fullR11_acceptance': False, 'router_tool_observation': {'evidence_kind': 'Observed terminal tool-return; no separate original raw stdout file was persisted', 'read_only_commands': ['C:/Python314/python.exe -I scripts/sync_state.py status', 'C:/Python314/python.exe -I scripts/sync_state.py deploy --dry-run'], 'status_result': 'ahead0 behind0 stateup0 down0 conflicts0 routerreachable drift6', 'deploy_result': 'exit0 deploy: nothing to deploy', 'manifest_entries': 16, 'router_writes_or_runtime_readiness_claimed': False}, 'next': 'Commit fixedtest+HF/SAME2 and normal sync; one original whole on fresh published freeze, root+peer completed audit before any edits.'}, indent=2) + '\n').encode())
m = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
idx = m / 'MEMORY.md'; raw = idx.read_bytes(); old = raw.splitlines(keepends=True)[0]
assert b'focused3368P+1scopeFAIL' in old
ending = b'\r\n' if old.endswith(b'\r\n') else b'\n'
idx.write_bytes(b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME exact hash-policy167GREEN dualclosed/union3387; commit then normal funding-knowledge whole982/SAME2/983. Heldauth98x4 closed/durationARMv3 pending release; router dryrun nothing to deploy (2026-10-22)' + ending + raw[len(old):])
topic = m / 'project_ai-trader-desktop.md'; raw = topic.read_bytes()
entry = b'\r\nSAME 2026-10-22 root01a16039 ACTIVE scope167CLOSED/WHOLECLAIM: exactonepolicy ae9f afterpublished64af/9115+SYNC/sourcepairf562/2029. NormalR11-FUNDING-HASH-POLICY/run0001 GREEN167(149old+18new)/0otheroutcomes, hostfa9e/rootccf5/peera6a6 CLOSED982/SAME2/983/headstatus. Prior3368minus148oldscope=3220other unchanged+167freshdisjoint=3387, NOTsingle3387run/NEW40notrepeated. OldREDimmutable. NEXTcommitfixedtest+HF/SAME2/SYNC thenONEoriginalwhole R11-FUNDING-KNOWLEDGE-CANONICAL/freshpublished982/SAME2/983/imageb04f/locks/ledger/baselineoriginal, freezeactualdocs/memoryuntilterminal+dualrawaudits. Newcomponentacceptancepending/fullR11/69/18P/ENTRY/nativeClock/UTC/current/economicsincomplete. Heldauth98x4 packet9302/rootcebe/executionpeer0818closed (r11sourceauthor/disclosedexecutionindependence; sourcepairroot0936/linuxdf1a); noactualSI3/fullowner. DurationARMharnessv3 f248/plane815 prepared, oldv1/v2unexecutedmetadataflawsretained; rootv2reviewc6f4NOTv3release, freshactualguardafterwholecheckpoint/source981private/43+4each/300/product5sunchanged. USERrouterleavingcheck: normalreadonlystatusreachable/drift6,state0/aheadbehind0; directnormaldeploy--dry-run exit0 NOTHINGTODEPLOY/all16manifestfilesmatch. Genericinventoryexcludesmounts/largefiles; no pending6installinference. No routerwrites; newR11notdeployready/DeepSeekruntimeandrouterperformancefuturehome-networkneeded. Developmentcontinuesawayfromrouter; otherRCclaimuntouched. CacheKCF01dispatch andB8/CFEminimalownercontractparallel. Sameproject/main/sharedmemory/rootsoleactualwriter.\r\n'
assert entry not in raw
topic.write_bytes(raw + entry)
print(json.dumps({'checkpoint_sha256': sha(out), 'next_label': 'R11-FUNDING-KNOWLEDGE-CANONICAL'}))
