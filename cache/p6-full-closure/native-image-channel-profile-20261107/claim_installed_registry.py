from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p6-sbox-role-bootstrap'
BASE='fd0eccbcca790b494bd84fc5d603c508197f7b8a'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip()==BASE
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK)
inputs=ROOT/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs'
for name,pin in [('INSTALLED_REGISTRY_IMAGE_PRODUCER_PREFLIGHT_E11.json','621053726c1c415d76dea71fac8cc8fa08ae9fc07b05d24de3c8ddd858d5cac9'),('INSTALLED_REGISTRY_SHARED_ENDPOINT_CLARIFICATION_E11.json','8e4a09554951e71fc0c21dcfbab4daa8a70943c03a27173334075655a1f98902')]:
    assert hashlib.sha256((inputs/name).read_bytes()).hexdigest()==pin
paths=['scripts/deploy/build_image_context.py','deploy/router/Dockerfile','deploy/router/supervisor_image.py','tests/unit/deploy/test_image_context.py','tests/unit/deploy/test_image_channel_profile.py','tests/unit/deploy/test_image_registry_metadata.py']
assert all((WORK/p).is_file() for p in paths[:-1]) and not (WORK/paths[-1]).exists()
uid=ROOT/'.claude/worktrees/p5-live-runtime-inputs'
assert (uid/'src/trader/sys/service/sbox_channel.py').is_file() and (uid/'tests/unit/service/test_sbox_channel.py').is_file()
claim={
 'status':'ROOT_ENGINEERING_ACK_AND_EXACT_SUPPLEMENTAL_CLAIM_BEFORE_SOURCE',
 'goal':'Actual installed registry metadata producer consumed by E17 keyless faces; continue existing PR131/134 goals, no new PR/memory',
 'effective_plan':{'P5':'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d','SI':'7298b6ecc32f4abc5b5f92438d3ed884bdc7083eec78ad4e242e830184e27d5d','clauses':'P5 AM5 2187/2192/2248/2250; SI4/SI5, SI9 installed IMAGE ownership; no current signed-slot authority transfer'},
 'publisher':{'owner':'E11 author / Root integrated reviewer / win-naji','branch':'codex/p6-sbox-role-bootstrap','base':BASE,'files':paths,'new_file_only':paths[-1]},
 'consumer':{'owner':'UID / uid_peer_causal_repair / win-naji','files':['src/trader/sys/service/sbox_channel.py','tests/unit/service/test_sbox_channel.py'],'existing_consumption':'src/trader/sys/service/execution_bootstrap.py; already UID-owned'},
 'frozen_runtime_contract':{'path':'/run/trader-sbox-channel/registry.json','directory':'Root0:core1001 mode0750, same existing held nonblocking Root policy lock','file':'Root0:core1001 mode0440, regular single-link, anchored held/named exact bytes, atomic file+parent fsync, conditional own-inode withdrawal, all independent resources retired','outer_fields':['format','registries'],'format':'trader.sbox-registry-metadata.v1','registry_fields':['venue','source_sha256','rows'],'venues':['BINANCE','BYBIT','OKX'],'rows':['endpoint_id','segment','operation','method','path','algo_params_verified'],'encoding':'canonical JSON UTF-8 plus exactly one LF; strict original enum/type/null/bool/hash/duplicate semantics','source_sha256':'Exact installed original authoritative AllowList JSON bytes; never reserialized bytes','alias_rule':'Preserve every original six-field Core row in original deterministic table order. Legitimate repeated Bybit endpoint IDs with distinct original operations are not duplicate records; endpoint projection chooses deterministic equivalent original record only when method/path/segment/proof agree. Conflicts, duplicate full records and ambiguous rows refuse. Binance original full-row check remains unchanged.'},
 'build_artifact':{'path':'core-builder-subsets.json','format':'trader.core-builder-subsets.v1','fields':['format','sources','registries'],'sources':'Exact three fixed original Core trade_endpoints.py source SHA256 values from the verified frozen source map; no imports/eval of caller code','registries':'Three fixed venue records, each {venue,rows}; exact original six native Core WriteRow fields/enum values, deterministic original row order. No capability/proof promotion.','installed_validation':'Reuse whole actual _sbox_program source census. Original installed SafeBox AllowList parser validates whole authoritative tables; actual original supported/enabled/static-licensed non-guard-only WRITE rows must match Core subset endpoint/method/path/segment. Runtime LiveLock/slot/account licensing remains separate. Exact installed artifact custody and context manifest bind the metadata to IMAGE; no new approval flag.'},
 'fixed_probe_engineering_ack':{'existing_budget':'Reuse existing IMAGE PROBE_SECONDS=60, no increase/new effect budget or renewal','executable':'Only fixed /opt/sbox-bootstrap/venv/bin/python -I -B with immutable reviewed pure metadata code, no caller arguments/path/commands','identity':'Use existing ServiceSpec sbox UID1010/GID1010, clear groups/caps, NNP, original resource guard; clean spec environment, stdin DEVNULL, close all inherited descriptors, no FD3/key/listener/credential/environment donor','lifetime':'One retained original owned subprocess, actual terminal/reap required before publication and before borrowed resource disposal; timeout/exception/cancel must retire the owned process. No retry/second constructor or generic Root child API. Fixed verified parser/probe has no child-spawn/network/vault/init effects.','output':'Public closed canonical metadata only, bounded with existing MAX_META before emitting/accepting; malformed/nonzero/oversize/unknown result holds existing SSH maintenance before ONE supervisor constructor. No stderr/input/path leakage.'},
 'unchanged':'Original read policy exact8 fields, software_live_lock/license, native peer enforcement, actual SafeBox allowlist/Guard/slot, all product budgets. No key/Root-init/slot/GO-LIVE or private exchange action authority from metadata.',
 'checks':'Preserve old failures; no replay GREEN unless changed dependency affects it. Actual new source/context/census/parser projection, aliases/conflicts/disabled/guard-only/null-bool-proof preservation, protected file tamper/foreign/newer/cleanup and actual consumed reader controls. H1-H5 before any old product function move/split; current full gates/integrated review and genuine native purpose remain required.',
 'scope_release':'Root releases ONLY whole test_image_context.py to E11 for this actual build-context companion, preserving all original COPY/wheel/source/root/census assertions; no other Root/Claude paths change.',
 'phase_accepted':False,'deployment_released':False,
}
out=Q/'INSTALLED_REGISTRY_ENGINEERING_CLAIM.json'; assert not out.exists(); raw=(json.dumps(claim,indent=2)+'\n').encode('utf-8'); out.write_bytes(raw)
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
for work in (ROOT,):
    h=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip(); lines=(work/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines(); changes=[]
    for prefix in ('- **P6 actual sbox role bootstrap CURRENT','| P6 actual sbox role bootstrap |'):
        rows=[l for l in lines if l.startswith(prefix)]; assert len(rows)==1
        suffix=(' SUPPLEMENTAL INSTALLED-REGISTRY CLAIM BEFORE SOURCE: E11 owns exact six paths in INSTALLED_REGISTRY_ENGINEERING_CLAIM.json, based on PR131fd0eccbcc; UID owns existing sbox_channel.py + whole test_sbox_channel.py consumer, bootstrap already leased. '
         'Root freezes the canonical registry.json contract, exact original six-field Core subset records and genuine installed whole AllowList parser/census, including equivalent Bybit aliases. '
         'Root engineering ACK reuses fixed IMAGE PROBE_SECONDS60 under original sbox1010 uid/cap/group drop, clean env/no inherited key or FDs, bounded public metadata output and mandatory owned terminal/reap before publish; no new effect deadline or Root API. '
         'Protected sibling file uses the actual policy lock/custody and never claims signed active-slot/write/LiveLock approval. '
         'Exact6 E11 files: build_image_context.py, Dockerfile, supervisor_image.py, whole test_image_context.py, whole test_image_channel_profile.py, NEW whole test_image_registry_metadata.py. Root releases only that conditional context fixture for this goal. '
         'Next: E11 publishes branch claim before source, builds actual producer/controls, UID consumes closed metadata; Root reviews integrated result. No source/schema/allowlist/MANIFEST/phase/deploy waiver.')
        old=rows[0]; changes.append((prefix,old[:-2]+suffix+' |' if old.startswith('|') and old.endswith(' |') else old+suffix))
    mod.update(work,h,'docs: claim exact installed registry producer and fixed native validator contract',changes,
     '- ROOT سُلّم نقص بيانات قائمة العمليات المسموحة لصاحب الصورة بعقد محدد وفحص مستقل لاحق؛ هو بيانات من المصدر المثبت، ولا يمنح موافقة تداول أو يتجاوز شروط الخزنة.',True)
print(json.dumps({'claim_sha256':hashlib.sha256(raw).hexdigest(),'publisher_files':paths}),flush=True)
