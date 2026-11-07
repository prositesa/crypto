from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
P=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/private-source-transition-20261106/combined140-146-current-foundation-preflight/COMBINED_CURRENT_FOUNDATION_INTEGRATION_PROPOSAL.json'
def run(*args):return subprocess.check_output(args,cwd=ROOT,encoding='utf-8').strip()
assert run('git','status','--porcelain')==''
assert hashlib.sha256(P.read_bytes()).hexdigest()=='e957ce04b5b540c9a3e2f5c06b5a8aafd7706f12c317c8fc4a2cca238f0004f2'
claim={
 'owner':'E11 / Root integrated reviewer / win-naji',
 'branch':'codex/p6-private-vault-migration-source','current':'eca7eefcd94b741fbd4e5f3f3238832a36bd191e',
 'ordinary_incoming':['def99b3c154b0f919434a76ac99a2331dc47e1b5','6abc1f5f01ddad1126f91f0841449abce8b5fb36'],
 'registry_source':'8bc0a96ed397ee34605542d6b701c1c892122429',
 'custom_resolution_paths':['deploy/router/supervisor_image.py','src/trader_safebox/data/MANIFEST.toml','tests/unit/deploy/test_image_channel_profile.py','tests/unit/deploy/test_brain_clock_daemon_relay.py'],
 'scope':'Same PR142 foundation integration, ordinary incoming source plus exact four-file helper/pin/fixture resolution and coordination; no new product scope or arbitrary kernel edits.',
 'IMAGE':'Preserve both private-source and policy/registry helper closures. One run_services keeps actual source-held decision before metadata admission and real bind_sbox_source plus independent owned cleanup. Recompute literal KERNEL_SHA from real auto-merged kernel.',
 'MF':'Root serializes this exact release: preserve all original non-FILE/LOCKED fields and current142 scope; refresh only actual merged FILE member hashes (no stale315 takeover). Save all conflict stages and semantic row matrix.',
 'relay':'ONLY literal _KERNEL_SHA update to same actual merged kernel, whole source/tests retained.',
 'channel_fixture':'WHOLE existing module: explicit actual DirectoryData.read_intentNone/close and SupervisorData.bind_sbox_source port with actual wrapper ServiceSpec, plus source-held negative. No unreachable (None,False), assertions dropped or fake Root approval.',
 'checks':'Final frozen-source literal/reserved names and input/grant/lock/H1-H5 qualification; genuine affected source/manifest/context/wheel/census/harness/composition checks only. Root integrated resolution review before ONE changed-source full Tools+A+B; old142 INFRA cause UNKNOWN.',
 'native_reuse':'Old27,15,20 stay bounded. Qualify actual consumed APIs/package import/closure; fresh current162 source/wheel/census needed, never rebind161 payload to new source. Replay only concretely changed native scope if required.',
 'full_gate_released_by_this_claim':False,'phase_accepted':False}
(Q/'CURRENT_FOUNDATION_INTEGRATION_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
body=('Current clean sourceeca7eefcd contains the ordinarily integrated native proc successor, with bounded27 retained. '
 'E11 CLAIM BEFORE SOURCE now ordinary integrates actual PR140def99b3c (including exact1318bc registry7) plus PR1466abc1f5f into SAME PR142 branch. '
 'Root releases only precise custom IMAGE/MF/test_image_channel_profile/test_brain_clock_daemon_relay resolution. '
 'Preserve both IMAGE private-source/metadata closures, actual source-held-before-admission and bind_sbox_source/cleanup; derive both kernel pins from actual merged kernel. '
 'MF retains original non-FILE/LOCKED fields and current142 scope, only exact actual merged FILEhash refresh, with all conflict stages/row proof. '
 'DATA fixture gets actual directory/bind ports and source-held negative, never unreachable (None,False). '
 'Final input/architecture/harness/context/wheel/census/manifest/source controls and Root integrated resolution review precede ONE current Tools+A+B; full gate not released yet. '
 'Package162 requires fresh current artifacts/census, no old161 payload rebinding. Old native27/15/ordinary20 remain bounded, qualify changed dependencies and rerun only concretely affected scope. '
 'Original4b4ca48c full gate INFRA/exit3, A/B10882.98s around77percent, rawb6d52b2558bc9fc9e7c4966177b701a4513167917927d3da4a12bdf94a7718e1, ToolsGREEN/afterguardsheld/CID0 remains preserved, CAUSEUNKNOWN; no node/stack and no attribution to Claude seeded failure. '
 'Evidence native-execution-prerequisites-20261107/CURRENT_FOUNDATION_INTEGRATION_CLAIM.json and combined proposal e957ce04. '
 'Actual Root init/authenticated genesis/pins/STATE/slot/normal startup/full review/verified merges/release/deploy/full5/6 remain OPEN.')
path=ROOT/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8');lines=text.splitlines(keepends=True);count=0
for i,line in enumerate(lines):
 if line.startswith('- **P6 SI9 authenticated initialization and recovery CURRENT '):
  lines[i]='- **P6 SI9 authenticated initialization and recovery CURRENT (Root proc author / E11 integration and gate / win-naji; PR142 DRAFT):** '+body+'\n';count+=1
 elif line.startswith('| P6 SI9 authenticated initialization and recovery |'):
  lines[i]='| P6 SI9 authenticated initialization and recovery | Root proc author / E11 integration and gate / win-naji; PR142 DRAFT | '+body+' |\n';count+=1
assert count==2
text=''.join(lines);assert path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: claim current foundation integration and exact resolution scope'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
head=run('git','rev-parse','HEAD');assert run('git','ls-remote','origin','refs/heads/main').split()[0]==head
print(json.dumps({'main':head,'claim_sha256':hashlib.sha256((Q/'CURRENT_FOUNDATION_INTEGRATION_CLAIM.json').read_bytes()).hexdigest()}),flush=True)
