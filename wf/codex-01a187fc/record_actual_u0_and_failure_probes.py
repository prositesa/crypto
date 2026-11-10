from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
E = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/current-bridge-source-v1'

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def save(p, value):
    assert not p.exists(), p
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return digest(p)

u0 = {
    'format': 'root.actual-user-u0-projection.v1',
    'utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'provenance': 'Structured projection of user-pasted RouterOS command results in this chat; NOT a verbatim terminal transcript. Original raw U0-01/02/03 retained separately. No environment values reproduced.',
    'original_list_commands': 40,
    'original_list_received': 40,
    'command30_replaced_before_user_execution': 'Allowlisted getters for id/name/root-dir/layer-dir/mountlists replace broad /container/print detail because command5 unexpectedly emitted env-current.',
    'router': {'version': '7.25', 'architecture': 'arm64', 'cpus': 16, 'memory_GiB': 16, 'board': 'CCR2116-12G-4S+'},
    'nvme1': {'mounted': True, 'rw': True, 'fs': 'ext4', 'size': 1000204886016, 'free': 781444108288},
    'startup': {'script': 'start-trader-vps', 'wait_nvme_seconds_max': 180, 'starts_only': 'trader-vps', 'recorder_after_delay_seconds': 15, 'other_scheduler': 'auto-classify-devices; complete source inspects waiting DHCP leases and flushes DNS, no container calls'},
    'carrier': {'container_id': '*4', 'name': 'trader-test', 'image_file': 'nvme1/trader-test-0.1.3-arm64.tar', 'tag': '0.1.3', 'root': '/nvme1/test/root2', 'layers': '/nvme1/test/layers2', 'mountlist': 'test', 'data_mount_id': '*5', 'data_mount_src': '/nvme1/test/data', 'data_mount_dst': '/data', 'data_mount_mode': 'rw', 'start_on_boot': False, 'privileged': False, 'memory_high_GiB': 5, 'memory_max_GiB': 6, 'default_healthcheck_cmd': '', 'image_id_print_and_actual_getter': 'f4a9c3f03d727dd705729aacfafead02af33b4f8fa852d17be0f933a43974d47'},
    'config': {'layer_dir': '/nvme1/containers/layers', 'tmpdir': '/nvme1/containers/tmp'},
    'existing_containers': [
        {'id': '*1', 'name': 'trader-vps', 'root': '/nvme1/vps/root', 'layers': '/nvme1/containers/layers', 'mounts': 'vps'},
        {'id': '*4', 'name': 'trader-test', 'root': '/nvme1/test/root2', 'layers': '/nvme1/test/layers2', 'mounts': 'test'},
        {'id': '*9', 'name': 'trader-test2', 'root': '/nvme1/test2/root', 'layers': '/nvme1/test2/layers', 'mounts': 'test2'},
        {'id': '*A', 'name': 'trader-test3', 'root': '/nvme1/test3/root', 'layers': '/nvme1/test3/layers', 'mounts': 'test3'}],
    'mounts': {'total': 12, 'all_modes': 'rw', 'each_list': ['test', 'test2', 'test3', 'vps'], 'destinations_each': ['/home/trader', '/data', '/etc/ssh/keys']},
    'veths_running': {'veth-test': '172.31.0.3/24', 'veth-test2': '172.31.0.4/24', 'veth-test3': '172.31.0.5/24', 'veth-vps': '172.31.0.2/24'},
    'absence_censuses': {'address_172_31_8': 'EMPTY', 'route_172_31_8': 'EMPTY', 'container_si9b': 'EMPTY', 'mountlist_si9b': 'EMPTY', 'envlist_si9b_count': 0, 'file_si9b': 'EMPTY'},
    'inspected_syntax': {'container_add_and_set': True, 'mount_add_mode': True, 'shell': ['as-value', 'cmd', 'line-separator', 'no-sh', 'timeout', 'user', 'workdir'], 'file_copy': ['<number>', 'name'], 'file_add': ['contents', 'name', 'type'], 'container_stop': ['<numbers>'], 'file_remove': ['<numbers>'], 'env_remove': ['<numbers>'], 'mount_get': ['<number>', '<value-name>', 'as-string', 'as-string-value']},
    'mount_mode_completions': ['ro', 'ro,noexec', 'rw', 'rw,noexec'],
    'logging': {'memory_action_name': 'memory', 'lines': 1000, 'stop_on_full': False, 'current_count': 1000, 'rules': {'info': 'memory', 'error': 'memory', 'warning': 'memory', 'critical': 'echo'}, 'required_floor_unchanged': 4096, 'disposition': 'P-ROS12_HOLD_NO_CONFIG_CHANGE'},
    'parent_directory': {'name': 'nvme1/test', 'type': 'directory', 'last_modified': '2026-11-05 17:36:12', 'id': '**7JSDYAir9oA0n9OXBbgy', 'id_repeated_stable': True, 'id_grammar': 'Opaque file identifier; do not impose container HEX grammar'},
    'commands35_40_results_in_order': ['num', 'nil', 0, '/nvme1', 'ab', 0],
    'actual_getter_followups': {
        'image-id': {'supported': True, 'matches_print': True},
        'status': {'supported': False, 'exact_error': 'input does not match any value of value-name'},
        'completion': {'running': True, 'stopped': True, 'starting': True, 'stopping': True, 'deleting': True, 'downloading/extracting': True, 'download/extract failed': True, 'starting-with-healthcheck': True, 'healthy': True, 'unhealthy': True, 'healthcheck-status': True},
        'running': {'actual_print': 'true'},
        'stopped': {'actual_print': '', 'actual_type': 'nil', 'context': 'The same carrier is RUNNING; not an actual stopped-state observation'},
        'healthcheck-status': {'actual_print': '', 'disposition': 'NO_HEALTH_SUCCESS_CREDIT'}},
    'still_open': ['Governed no-env allowlist U0 successor', 'State predicates rebind from actual flag fields; actual STOPPED value only from future U1', 'P-ROS12 log capacity solution; floor4096 retained', 'Actual U1 identities and field modes', 'Root stage1/final ACK and actual ACK size', 'Protected role window, actual role execution, cleanup and acceptance'],
    'router_effects_performed_by_root': False,
    'stage1_or_final_ACK_created': False,
    'protected_window_open': False
}
u0sha = save(D / 'u0-9d92eeda/ACTUAL_U0_PROJECTION.json', u0)

n = Q / 'DIAG-PAPER-CALLCOST-A80-ARM-A'
actual = json.loads((n / 'ROOT_ACTUAL_RESULT.json').read_bytes())
assert digest(n / 'ROOT_ACTUAL_RESULT.json') == '6b1058e2f889a7e8622aadd3ccbaabe28411a3e520c00d182ace155be8637f42'
raw = (n / 'actual-results/router-pytest-A.log').read_bytes()
messages = [line for line in raw.decode('utf-8').splitlines() if line.startswith('E ') and 'Failed: actual native history/quality unavailable' in line]
assert len(messages) == 1
message = messages[0]
decoder = json.JSONDecoder()
def after(marker):
    assert message.count(marker) == 1
    return decoder.raw_decode(message.split(marker, 1)[1])[0]
trace = after('original_http_trace=')
paired = after('paired_quality=')
assert trace['cost_observer_enabled'] and trace['cost_measurement'] == 'INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED'
assert trace['monitoring_masks']['qualified'] and trace['monitoring_masks']['global_active'] == 0
published = [r for r in trace['page_observation']['rows'] if r.get('publication') == 'PUBLISHED']
costsha = save(n / 'ROOT_CALLCOST_FRONTIER.json', {'head': actual['head'], 'result_sha256': digest(n / 'ROOT_ACTUAL_RESULT.json'), 'raw_sha256': hashlib.sha256(raw).hexdigest(), 'actual_result': {'outcomes': actual['outcomes'], 'identity': actual['identity'], 'router': actual['router']}, 'cost': {k: v for k, v in trace.items() if k.startswith('cost_')}, 'monitoring_masks': trace['monitoring_masks'], 'page_observation': trace['page_observation'], 'paired_quality': paired, 'published_page_count': len(published), 'not_inferred': ['No nested totals sum', 'No exclusive or sole-causal performance claim', 'No readiness/P4/PRIMARY/accepted order/phase credit']})
http = Q / 'DIAG-HTTP-HANDOFF-D10-X86-A/ROOT_ACTUAL_RESULT.json'
assert digest(http) == '0bbb79d8b15aa6a804240f74d2767a94078a3ae867169101e0143d00da55623c'
http_result = json.loads(http.read_bytes())
assert http_result['outcomes'] == {'passed': 3}
review = E / 'RECON_OPERATING_BRIDGE_INTEGRATED_SOURCE_REVIEW.json'
assert digest(review) == 'cadfb985eae246ea9d4e36d9a60a1247a2cc1fc6cdd98bb4b0e661c36c202e6b'

hf = R / 'docs/HANDOFF.md'
oldraw = hf.read_bytes()
text = oldraw.decode('utf-8').replace('\r\n', '\n')
now = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {now} TO ROOT: ActualuserU0 original40 received inclcommand30privacy-safeallowlist replacement; structuredprojection{u0sha}/u0-9d92eeda/ACTUAL_U0_PROJECTION.json explicitlyNOTverbatimRAW/noenvvalues. Actualcarrier*4/image0.1.3/root2/layers2/mount*5rw/getterimagef4a9 matchesprint; allsi9b/address/route/filecensusesempty/env0/mountmodes4/directorytype+opaqueIDstable/last6expressions measured. NEWactualstatusgetterREFUSED; completionexposesrunning/stoppedflags, runningtrue/stoppednil/healthcheckempty. No stoppedorhealthsuccessinferred; governedstatepredicates/U0allowlistsuccessor beforeACK. Actualmemorylog1000/current1000 belowUNCHANGED4096floor P-ROS12HOLD; no globalsettingchanged/transport/RootACK/rolewindow. Actuala80callcostnative1FAIL1teardownERROR99s/CLEAN/complete+removed/6b1058e2, masks14qualified/global0/COST3enabled5, inclusiveprefixoverheadUNQUALIFIED; frontier{costsha}, actualpages{len(published)}PUBLISHED. Copy6666calls total14.865s/max281ms, publish5264 total15.878s/max293ms, quality23 total6.041s/max506ms; nestedoverheadtotalsNOTsummed/noexclusivecausalorperformancegrant. ActualHTTPd10baseline3localPASS33.1s/CLEAN/0bbb79d8/product676exact; testedcancelscheduleNOTreproducer, nativeFIRST3UNRUN/no productfix. CurrentS9defaultPG267 terminal0/CLEAN/public2565+metadata2566held/179paths, integratedreviewcadfb985 OPEN2_SOURCE_ONLY: genericphysicalcheck breaksnormalRAMreturnaftercollect; firstpreparedEOFrequirecallbacknotauthenticated. E11SAMEclaimedbranchbe58 repairsONLYtheseexactfindingswithstrictcontrols/statics/freeze, all31+actualeffectsclosedpositive/defaultremainHOLD. Full5/6OPEN/noClaudepoll.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
rows = {
    '| P6 SI9 authenticated initialization and recovery |': '| P6 SI9 authenticated initialization and recovery | Root01a187fc / actualuserU0 / win-naji | Original40results+safecommand30 recorded ACTUAL_U0_PROJECTION '+u0sha[:8]+'; carrier*4/root2/image0.1.3/data*5rw/imagegetterf4a9; statusunsupported/runningtrue/stoppednil/healthblank. Governedallowlist/statepredicate rebind pending, STOPPEDfutureU1only. Log1000<4096 P-ROS12HOLD/floornotrelaxed. Existingimage23/control335x86+335ARM/reviewheld; no ACK/transport/rolewindow. Actualroles/lifecycle/wholegates/release/full6OPEN. |\n',
    '| P5 native HTTP cancellation cleanup |': '| P5 native HTTP cancellation cleanup | Root01a187fc / win-naji | Actuald10baseline3localPASS33.1s/CLEAN/sourceheld/0bbb79d8; product676EXACT. Testedcancelschedule NOTreproducer; AnyIOhandoff/historicalPAPERcauseUNKNOWN. FIRSTnative3UNRUN; no dependency/productfix beforeactualcause. |\n',
    '| P5 nonempty S9 operating recovery facts |': '| P5 nonempty S9 operating recovery facts | E11two-source-repairs / Rootqualification / Reconsamebatch / win-naji | 267defaultPG0/CLEAN/public2565+metadata2566held/179paths. Reviewcadfb985 OPEN2_SOURCE_ONLY: genericphysicalcheck breaksRAMreturn; firstEOFrequirecallback witnessmissing. E11samebranchbe58 claimed/pushed beforefix; Source31UNRUN/actualeffectsclosedpositive/default/midnight/fullS9HOLD. Protectedmetadata-onlytruthretained. |\n',
    '| P5 PRICE native target integration |': '| P5 PRICE native target integration | Root01a187fc / win-naji | Actualnewa80callcostnative1FAIL1teardownERROR99s/CLEAN/complete+removed6b1058e2; all14masksqualified/global0/COST3=5/INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED. Actualcopy6666/publish5264/quality23; no nestedsum/solecause/performanceacceptance. FirstP4/PRIMARY/MARKETunreached; measuredcopytype/callsite+ownedHTTPcause next; old676RED retained/no unchangedretry. |\n',
    '| Phase 6 full closure (then 7, then 8) |': '| Phase 6 full closure (then 7, then 8) | Root01a187fc / win-naji | OPEN. Actualimagec4/new9d92+S1static23PASS; controls1d335x86+335ARM/CLEAN/removed7ce held. UserU0original40actualreceived/projection; unsupportedstatusrequiresflagrebind/log1000below4096HOLD. U1/Rootroles/device+daemon/SafeBoxlifecycle/wholegates/review/verifiedmerges/release+deploy/finalacceptanceOPEN. No transport/RootACK/window;7/8paused. |\n'
}
lines = text.splitlines(keepends=True)
for prefix, replacement in rows.items():
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1, prefix
    lines[hits[0]] = replacement
text = ''.join(lines)
text = text.replace('جُهزت خطوة قراءة معلومات RouterOS فقط؛ نحتاج ناتجها الأصلي قبل ربط الحقول والصلاحيات والتشغيل الفعلي.', 'اكتملت قراءات RouterOS الأصلية؛ ظهر اختلاف فعلي في حقول الحالة وسعة السجل، ويجري ربط الحزمة بهما قبل أي تغيير أو تشغيل.')
text = text.replace('لا أمر مطلوب من المستخدم على الراوتر الآن؛ التشغيل والنشر لم يُعتمدا بعد.', 'المستخدم أنهى قراءات الراوتر فقط؛ أوامر التغيير والتشغيل والنشر لم تُعتمد بعد.')
assert hf.read_bytes() == oldraw
hf.write_text(text, encoding='utf-8', newline='\n')
rules = '\n- RouterOS operator preflight must use allowlisted property getters: broad container detail can emit env-current values even when no env command is requested. Inspect actual get completions and measure type/value before rendering state predicates; RouterOS7.25 here rejects status and represents the inactive stopped flag as nil. Never infer STOPPED or health success from a missing flag/empty field, and never impose container-ID grammar on opaque file IDs. Preserve failed getter evidence and require actual stopped-role U1 observation.\n'
p = R / 'AGENTS.md'
p.write_text(p.read_text(encoding='utf-8').rstrip()+'\n'+rules, encoding='utf-8', newline='\n')
ledger = R / 'docs/spec/mistakes-ledger.md'
ledger.write_text(ledger.read_text(encoding='utf-8').rstrip()+'\n\n### 2026-11-10 Root: measure RouterOS getter types and restrict output\n\nU0 container detail unexpectedly included env-current; later broad detail was replaced before execution by allowlisted identity/path getters. No private key or secret value was copied to this ledger. The kit example status getter was tested and RouterOS refused it; actual completion and values instead show running=true and stopped=nil on the same running carrier. Actual directory file ID is opaque and differs from container HEX IDs. Results and failed getter retained in ignored structured U0 projection; health blank is not a pass. Subsequent kit must use measured fields/types, preserve stopped U1 requirement and maintain log4096 floor despite actual1000. No Root ACK, transport or RouterOS change occurred.\n', encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md', 'AGENTS.md', 'docs/spec/mistakes-ledger.md'], ['commit', '-m', 'Record actual router preflight and measured recovery blockers'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
print(json.dumps({'u0_projection_sha256': u0sha, 'cost_frontier_sha256': costsha, 'published_pages': len(published)}))
