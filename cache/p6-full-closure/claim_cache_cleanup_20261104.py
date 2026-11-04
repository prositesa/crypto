from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
path=root/'docs/HANDOFF.md'
raw=path.read_bytes()
text=raw.decode('utf-8')
anchor='## Now (current entries only; 2026-11-04)\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'\n- **Generated cache cleanup CLAIM (ROOT01a187fc / win-naji; user2026-11-04):** Userexplicitlyrequests removing useless/regenerablecache from laptop AND GitHub while5/6continue. Firstboundedselection directfinishedtask mypytypedb/JSON/cachemarkers only; activefinancial/venue/sync tasks excluded, unknownchildrenkept. Inventory+path/reparse/mtime validation before localrecursive removal; remoteONLYsameclassifiedsync-statepaths, ordinaryverifiedcommit/nohistoryrewrite/statecheckout. Source/plans/unmergedcode/testevidence/archives/credentials outside deletion. Syncwhole-round/remote-push notclaimeduntilverified; no lockbreak/globalallow-deletions. NEXTclassifiedinventory→exactlocalremoval→selectedremotecommit withoutwatchrace.\n',1)
anchor='| Task | Machine | State |\n|---|---|---|\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'| Generated obsolete caches local + GitHub | ROOT01a187fc / win-naji | Explicitusercleanup; directfinishedtaskgeneratedtypecachesonlyfirst; inventory/mtime/rootvalidation/local+exactremoteverificationNEXT, nohistory/source/evidencedeletion. |\n',1)
assert path.read_bytes()==raw
path.write_text(text,encoding='utf-8',newline='\n')
answers=root/'docs/spec/readme-answers.md'
old=answers.read_bytes()
decision='\n\n### 2026-11-04 — Remove obsolete generated caches locally and on GitHub\n\nThe user asks «كل شي ماعاد محتاجه امسحه خلاص لو مامنه فايده نهائيا» and explicitly «في كثير مراحل فيها كاشات غير مهمه احذفها من الجهاز والجيت هب». Remove classified obsolete/regenerable cache outputs from the canonical laptop project and their mirrored sync-state paths on GitHub while Phase5/6 work continues. This is cache cleanup, not deletion of unique source, unmerged work, plans, authoritative verification evidence or required recovery archives. Validate the exact selected paths/content class and current producers; preserve unknown/unreadable entries and report incomplete cleanup honestly. Use ordinary history-preserving Git updates; no force push, sync-state checkout, credential access or active-lock break.\n'
assert answers.read_bytes()==old
answers.write_bytes(old+decision.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md','docs/spec/readme-answers.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','docs: authorize classified obsolete cache cleanup locally and on GitHub'],cwd=root,check=True)
subprocess.run(['git','push','origin','main'],cwd=root,check=True)
