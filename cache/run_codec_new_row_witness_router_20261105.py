from pathlib import Path
import subprocess,sys,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/control-fallback-codec';label='P5-CODEC-ROW-WITNESS-9351'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip().startswith('9351dd5fb')
assert hashlib.sha256((tree/'tests/unit/service/test_control_fallback_codec.py').read_bytes()).hexdigest()=='202a1a92a2f1687394faa830c065126122b6ea19b442e3d7c3d7173bbebe3448'
assert hashlib.sha256((tree/'src/trader/sys/service/control_fallback_codec.py').read_bytes()).hexdigest()=='6861501a2e1995a7b97347215ff3b196b9af1148f0ac11a8cdf480eaa42760bb'
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/freeze_committed_source.py'),str(tree),label],cwd=root,check=True)
archive=root/'.cache/continuation-20261024/linux-archives'/label
(archive/'scope-qualification.json').write_bytes(json.dumps({'scope':'ONLYnew1 actualcanonicalserializedrowdamage positive+negative','old767':'qualifiedownsource preserved; notrerun','production686150':'unchanged','claims':'codecDATAonly/no nativeidentity/filesystem/authority/fullphase','PR85':'DraftSIZE_HELD inheritedAdmin/Risk/Live prerequisites, this focusedtestcannotupgrade','ordering':'releasedrouter afterPR10397 strictcleanup; ARMfirst, x86UNRUN whileexclusiveUID59205'},indent=2).encode('utf-8'))
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/run_existing_tree_router.py'),str(tree),str(archive),'P5-CODEC-ROW-WITNESS-NEW1-ARM','tests/unit/service/test_control_fallback_codec.py::test_canonical_row_payload_damage_is_refused_under_unchanged_native_head'],cwd=root,check=True)
