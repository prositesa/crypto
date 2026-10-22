"""Apply root's explicit tracked Claude-config exclusion, metadata/counts only."""
import ast
import json
import shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
history=HERE/"history/runtime-count981-revision"
history.mkdir(parents=True)
names=("runtime_inner_linux_01a16039.py","runtime_host_guarded_linux_01a16039.py","prepare_runtime_source_linux_01a16039.py")
for name in names:
    shutil.copyfile(HERE/name,history/name)
for name in names[:2]:
    path=HERE/name
    text=path.read_bytes().decode("utf-8")
    assert "982" in text
    text=text.replace("982","981")
    ast.parse(text)
    path.write_bytes(text.encode("utf-8"))
path=HERE/names[2]
text=path.read_bytes().decode("utf-8")
text=text.replace("982","981").replace("976","975").replace("base980","base979")
old='    assert Path(label).parts[0] not in (".cache","_wf",".venv",".claude",".codex")'
new='    assert label == ".claude/settings.json" or Path(label).parts[0] not in (".cache","_wf",".venv",".claude",".codex")'
assert text.count(old)==1
text=text.replace(old,new,1)
anchor='assert len(entries)==len({r["path"] for r in entries})==980\n'
addition='''all_entries=entries
excluded=[row for row in all_entries if row["path"]==".claude/settings.json"]
assert len(excluded)==1
entries=[row for row in all_entries if row["path"]!=".claude/settings.json"]
assert len(entries)==979
'''
assert text.count(anchor)==1
text=text.replace(anchor,anchor+addition,1)
text=text.replace('write(HERE/"runtime-tracked980-git-inventory.json",entries)',
                  'write(HERE/"runtime-tracked980-git-inventory.json",all_entries)')
text=text.replace('"base_tracked_files":980',
                  '"base_tracked_files":979,"actual_commit_tracked_inventory":980,"excluded_tracked_config_metadata":excluded')
text=text.replace('"base979":980', '"base979":979,"actual_commit_tracked980":980,"excluded_tracked_config_metadata":excluded')
text=text.replace('Tracked-files-only cache test snapshot, not activecheckout/worktree/branch; no Git metadata, ignored settings/env/cache or account files copied.',
                  'Filtered tracked-files cache test snapshot: omit exact tracked .claude/settings.json without reading/copying/stubbing it. Also no ignored .claude/settings.local.json/env/cache/Git/account files. Not activecheckout/worktree/branch.')
text=text.replace('Copy actual tracked raw bytes at clean published ab154;',
                  'Copy979 actual tracked raw files at clean published ab154 after root explicitly excludes the one tracked Claude app config;')
text=text.replace('"source_static_packet141_unchanged":True}',
                  '"source_static_packet141_unchanged":True,"private981_not_whole_gate981":"Private=tracked979+new2/noClaudeconfigs; whole2gate981=actual980+ignoredlocal1. Counts coincide only, source inventories are distinct."}')
text=text.replace('"not_accepted":"Current CLKexception',
                  '"private981_not_whole_gate981":"Private snapshot=tracked979+NEW2, excludingtrackedClaudeconfig andallignoredconfigs; root whole2snapshot981=actual980+ignoredlocal1, a different inventory.",\n    "not_accepted":"Current CLKexception')
ast.parse(text)
path.write_bytes(text.encode("utf-8"))
(history/"revision.json").write_bytes((json.dumps({"root_decision":"Exclude exact tracked.claude/settings.json without content read/copy/stub; ignoredlocal/env/cache excluded too.","actual_commit_inventory":980,"included_original":979,"new2":2,"private_runtime_snapshot":981,"other_original_exact":975,"whole_gate981_different_inventory":True,"product_imports_collection_runtime":0},indent=2)+"\n").encode())
print("Prepared filtered981 count revision; no runtime executed.")
