"""Record bounded evidence and user's free-only decision in existing project notes."""
from __future__ import annotations
import hashlib
import json
import pathlib

ROOT=pathlib.Path(__file__).resolve().parent
REPO=ROOT.parents[2]
def load(name): return json.loads((ROOT/name).read_text())
smoke=load('offline-arm64-smoke.json')
assert len(smoke['steps'])==3 and all(s.get('exit')==0 for s in smoke['steps'])
raw=(ROOT/'account-signed-out-run0002.stdout.txt').read_text()
events=[json.loads(line) for line in raw.splitlines() if line.strip()]
ends=[e for e in events if e['type']=='status' and e.get('phase')=='turn_end']
assert len(ends)==1 and ends[0]['reason']['error']['code']=='ACCOUNT_SIGN_IN_REQUIRED'
assert not any(e['type']=='tool_call' for e in events)
assert 'ENOENT' in (ROOT/'account-signed-out.stderr.txt').read_text()
facts=load('router-readonly-facts.json')
assert facts['exit']==0 and facts['facts']['machine']=='aarch64'
files=['official-wheel-receipt.json','router-readonly-facts.json',
       'router-brains-readonly-inventory.json','router-brains-file-presence.json',
       'offline-arm64-smoke.json','offline-account-profile-probe.json',
       'offline-account-profile-probe-run0002.json','offline-account-profile.yml',
       'version.stdout.txt','version.stderr.txt','headless-help.stdout.txt','headless-help.stderr.txt',
       'headless-default-config.stdout.txt','headless-default-config.stderr.txt',
       'account-effective-config.stdout.txt','account-effective-config.stderr.txt',
       'account-signed-out.stdout.txt','account-signed-out.stderr.txt',
       'account-signed-out-run0002.stdout.txt','account-signed-out-run0002.stderr.txt',
       'offline-account-profile-v2.yml','account-effective-config-v2.stdout.txt',
       'account-effective-config-v2.stderr.txt','account-effective-config-v2-receipt.json',
       'independent-offline-arm64-review-01a15df5.json',
       'independent-offline-account-addendum-01a15df5.json',
       'independent-static-profile-v2-01a15df5.json']
report={
 'schema':'dsh-account-router-feasibility-bounded-v1','date':'2026-10-21',
 'user_decision':{'official_account_only':True,'api_key':False,'free_allowance_or_bonus_only':True,
                  'topup_or_paid_spend_authorized':False,'future_brain_candidate':True},
 'observed':{'official_vendor_arm64_runtime_version':'0.2.1-rc.2',
             'local_offline_emulated_version_help_config':'PASS',
             'local_account_profile_signed_out_refusal':'ACCOUNT_SIGN_IN_REQUIRED',
             'first_account_probe':'INFRA ENOENT pkg cache; preserved, not auth proof',
             'original_overlay_warning':'nonexistent session-title-first-prompt-llm row; retained, not auxiliary-model isolation proof',
             'final_static_overlay':'v2 corrects only session-title-llm ID; effective dump exit0/stderr empty; 17 tool-prefix rows disabled; runtime schemas still unproven',
             'router_arch':'aarch64','router_os':'Debian13','router_glibc':'2.41',
             'router_dsh_known_bin_exists':False,
             'router_ssh_forwarding':'DisableForwarding yes; AllowTcpForwarding no',
             'later_router_inventory':'85s timeout, then SSH banner timeout; no cause claim',
             'current_installed_directory_names':['agy-1.3.5','codex-0.162.1','copilot-1.0.95','ollama-0.40.3'],
             'historical_direct_successful_model_output':['claude','agy','grok']},
 'unproven':['actual-router dsh executable launch','actual-router account sign-in',
             'direct sign-in from remote phone portal; this release documents loopback/SSH-forward origins only',
             'user account free eligibility and balance','authenticated model JSON output',
             'restart/login/quota lifecycle','full runtime tool isolation','production brain adapter',
             'current account health for all existing providers'],
 'billing':'Official account route supports separate bonus wallets; no verified free-only billing switch or free grant for this account. Do not top up or consume paid balance.',
 'actual_authenticated_calls':0,'router_files_changed':False,'provider_credentials_read':False,
 'next':['Stable read-only router access; do not infer cause of timeout.',
         'At the existing provider phase, deploy the pinned official tool through sync deploy into isolated trader-brain/ai-dsh.',
         'Provide documented narrowly scoped loopback SSH forwarding on the user device for human browser sign-in; direct remote portal origin is unsupported in this release; do not add a product dependency on the laptop or copy passwords/tokens.',
         'Verify an actual free grant and a vendor-supported free-only consumption route or an account with no paid funds; one minimal call; stop at missing/expired quota.',
         'Validate returned JSON and final tool schemas, cancellation, login loss, quota and resource use before enabling as a brain.'],
 'sources':[
  'https://github.com/deepseek-ai/deepseek-harness/releases/tag/dsh-v0.2.1-rc.2',
  'https://pypi.org/project/deepseek-harness-runtime-bin/0.2.1rc2/#files',
  'https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.1-rc.2/packages/llm/llm-deepseek-account/README.md',
  'https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.1-rc.2/packages/credentials/deepseek-account-platform/README.md',
  'https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.1-rc.2/packages/bundle/headless/README.md',
  'https://www.deepseek.com/en/harness/terms-of-use/'],
 'pins':{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files}}
(ROOT/'bounded-audit-result.json').write_text(json.dumps(report,indent=2)+'\n')

def edit(path, transform):
    data=path.read_bytes()
    nl=b'\r\n' if b'\r\n' in data else b'\n'
    newer=transform(data,nl)
    if newer!=data: path.write_bytes(newer)

def handoff(data,nl):
    def enc(text): return text.replace('\n',nl.decode()).encode()
    start=data.index(b'- 2026-10-21 SAME checkout, Codex01a15df5/win-naji:')
    end=data.index(b'- SAME R11 loopback repair',start)
    para='''- 2026-10-21 SAME checkout/Codex01a15df5/win-naji: DeepSeek bounded account/router audit
  checkpoint. User opts in ONLY to existing FREE account allowance/bonus, with official
  sign-in and NO API key, top-up, purchase or paid-balance consumption. No free grant or
  free-only billing switch is verified. Existing provider phase remains the integration
  location; no production enable/adapter or R11 source change. Claim e4274ad5 was committed
  and ordinary-synced before probes; initial live lock was left intact.
  Official unmodified 0.2.1-rc.2 ARM64 wheel (17Oct, 96833408 bytes,71ed869e) has a bundled
  AArch64 runtime441f5559. Actual LOCAL Docker ARM64 emulation (network none, read-only,
  no account mounts) passed version/help/default-config; independent receipt de697245.
  Explicit account profile/offline run0002 reaches ACCOUNT_SIGN_IN_REQUIRED, exit1,
  no tool_call. Original run0001 is INFRA ENOENT vendor pkg cache, retained; only temporary
  cache mount changed, no HOME/vendor patch. This is not authenticated model success.
  Original overlay's nonexistent title row warning retained; separate v2 fixes ONLY the
  actual session-title-llm id. Effective v2 dump0/empty stderr,17tool-prefix rows disabled;
  no repeated model task and no full runtime-tool/auxiliary-model isolation claim.
  Independent signed-out/INFRA addendum8cc53ad4 and separate static-v2 review retained.
  Actual read-only trader-vps facts: aarch64/Debian13/glibc2.41; dsh known binary absent;
  SSH DisableForwarding yes/AllowTcpForwarding no blocks documented loopback-browser login.
  Direct remote/phone portal sign-in is not supported by this pinned release; the future
  supported user-device route must not make the product depend on the laptop.
  Later inventory hit85s then banner timeout; cause unknown, no reset/restart or deployment.
  Current opt directories: agy1.3.5,codex0.162.1,copilot1.0.95,ollama0.40.3; direct saved15Oct
  model successes only Claude/agy/Grok. No current account-health assertion for any brain.
  Evidence: .cache/ai-tools/dsh-account-router-20261021/bounded-audit-result.json and raw
  receipts; wheel/binary are local-only large downloadable artifacts, not blanket sync proof.
  NEXT actual-router launch + isolated ai-dsh/trader-brain deployment via sync deploy,
  narrow supported browser-login route, HUMAN sign-in, verified free grant/minimal request,
  JSON/tool-schema/quota/cancellation/resource checks in the existing provider phase. Until
  then DeepSeek stays technically PENDING/unavailable. R11 four-source-path claim remains
  untouched/on hold per user ownership answer (unsure; wait); exact R11 next step below.

'''
    data=data[:start]+enc(para)+data[end:]
    lines=data.splitlines(keepends=True)
    for i,line in enumerate(lines):
        if line.startswith(b'| DeepSeek official account login on router,'):
            lines[i]=enc('| DeepSeek official account login on router, future-brain feasibility audit (2026-10-21 user request) | laptop win-naji, Codex session 01a15df5-6257-7fc3-afe6-b80353d44d12 | BOUNDED EVIDENCE CHECKPOINT: official ARM64 offline boot3 PASS + signed-out account refusal; original cache-INFRA retained. Actual router/account/free-grant/JSON/tool-isolation/adapter still PENDING; no install/login/paid spend. User opts in FREE-ONLY/NO API key. Evidence `.cache/ai-tools/dsh-account-router-20261021/`; R11 source claim untouched. |\n')
    return b''.join(lines)

def answers(data,nl):
    marker=b'| DeepSeek free-account-only opt-in (2026-10-21)'
    if marker in data: return data
    lines=data.splitlines(keepends=True)
    row='| DeepSeek free-account-only opt-in (2026-10-21) | The user requests official account sign-in on the router without an AI API key, as a future brain; then explicitly allows using only a FREE account allowance/bonus without adding balance | Conditional opt-in supersedes the earlier blanket DeepSeek deferral only for the FREE-account route: no top-up, purchase or paid-balance spending; no API key, credential extraction or unofficial web-session adapter. Availability of an eligible free grant and a free-only billing route is NOT presumed. Without them the provider remains unavailable or abstains at quota exhaustion. Use the existing isolated trader-brain/provider integration phase; the bounded ARM64 offline boot/account-refusal audit is not an authenticated router test or permission to bypass phase/risk/JSON/tool checks. |'
    for i,line in enumerate(lines):
        if line.startswith(b'| AI tool downloads approved (2026-10-15)'):
            lines.insert(i+1,row.encode()+nl)
            return b''.join(lines)
    raise AssertionError('AI download decision anchor absent')

edit(REPO/'docs/HANDOFF.md',handoff)
edit(REPO/'docs/spec/readme-answers.md',answers)

memory=pathlib.Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md')
def mem(data,nl):
    marker=b'CURRENT 2026-10-21 DeepSeek FREE-ONLY bounded audit'
    if marker in data: return data
    note='''CURRENT 2026-10-21 DeepSeek FREE-ONLY bounded audit, SAME Codex01a15df5/win-naji:
User opts in official account/noAPIkey ONLY existing free allowance/bonus, no topup,
purchase or paid spend. Account free grant/free-only billing route unverified. Vendor
0.2.1-rc.2 ARM64 wheel71ed869e/local isolatedDocker boot/help/config3PASS + actual
offline account refusal ACCOUNT_SIGN_IN_REQUIRED run0002 (original pkgcache INFRA
retained); NO authenticated call or router install. Router read-only facts ARM64
Debian13/glibc2.41, dsh absent, SSH forwarding disabled; later SSH timeout, causeunknown.
Future provider phase still needs isolated trader-brain/ai-dsh, supported login route,
human sign-in/freegrant/JSON/tool-schema/quota/cancellation/resource proof. Remains
PENDING/unavailable; no phase/terms/risk bypass. Existing HANDOFF and readme-answers
contain exact status; evidence .cache/ai-tools/dsh-account-router-20261021/. R11 exact4
sourceclaim untouched, user unsure about active session ownership so wait. Historical
direct router model outputs Claude/agy/Grok; current opt dirs agy/Codex/Copilot/Ollama
do not prove current account health. SAME memory updated in place, no new memory.

'''.replace('\n',nl.decode()).encode()
    if data.startswith(b'---'+nl):
        end=data.index(nl+b'---'+nl,len(nl)+3)+len(nl)*2+3
        return data[:end]+nl+note+data[end:]
    return note+data
edit(memory,mem)
print(json.dumps({'result_sha256':hashlib.sha256((ROOT/'bounded-audit-result.json').read_bytes()).hexdigest(),
                  'tracked_docs_updated':['docs/HANDOFF.md','docs/spec/readme-answers.md'],
                  'existing_memory_updated':str(memory),'production_sources_changed':False}))
