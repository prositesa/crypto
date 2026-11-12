from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, subprocess, os
R = Path('C:/Users/NSDAA/CRYPTO')
D = Path('\\\\?\\' + str(R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, text=True, encoding='utf-8').strip()
raw = (D / 'stage1-actual-u0-prepared-9d92eeda/01-setup.rsc').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'
action = raw.decode('utf-8').splitlines()[63]
assert action == '/container/mounts/add list=si9b-ws src=nvme1/test/data/si9b/ws-si dst=/data/si mode=rw'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
N = D / 'partial-first-mount-20261112'
assert not N.exists(); N.mkdir()
observed = {
    'time': stamp, 'source': 'Actual user RouterOS terminal results',
    'layout16': {p: 1 for p in ['fresh/out','fresh/si','link-attest','link-sbox','oldvault','sb','tool','ws-out','ws-si','ws-si2','wsx-out','wsx-pos-out','wsx-pos-si','wsx-sb','wsx-si','wsx-si/nest']},
    'veth_ids': {'veth-si9b-ws': '*196','veth-si9b-wsx': '*197','veth-si9b-sbox': '*198','veth-si9b-probe': '*199'},
    'env_ids_list_key': {'*7':['si9b-ws','ROLE'],'*8':['si9b-wsk','ROLE'],'*9':['si9b-wsk','TRADER_VAULT_KEY'],'*A':['si9b-sbox','ROLE'],'*B':['si9b-sbox','TRADER_VAULT_KEY']},
    'public_fixture_value_comparison': 'SI9B_ENV_MATCH_5 (original source-declared public test fixtures; actual values never printed)',
    'isolation': {'bridge-ports':0,'list-members':0,'host-addresses':0,'subnet-routes':0},
    'mount_prefix_count': 0,
    'existing_containers': [
        {'id':'*1','name':'trader-vps','interface':'veth-vps','envlists':'vps','mounts':'vps','root':'/nvme1/vps/root','layers':'/nvme1/containers/layers'},
        {'id':'*4','name':'trader-test','interface':'veth-test','envlists':'test','mounts':'test','root':'/nvme1/test/root2','layers':'/nvme1/test/layers2'},
        {'id':'*9','name':'trader-test2','interface':'veth-test2','envlists':'test2','mounts':'test2','root':'/nvme1/test2/root','layers':'/nvme1/test2/layers'},
        {'id':'*A','name':'trader-test3','interface':'veth-test3','envlists':'test3','mounts':'test3','root':'/nvme1/test3/root','layers':'/nvme1/test3/layers'}
    ],
    'historical_abort_cause': 'UNKNOWN; empty filtered log and current passing layout do not establish earlier cause',
    'interpretation': 'Current exact isolated test resources match; no existing container consumes them. No historical ownership inference and no starts.'
}
(N / 'USER_CURRENT_IDENTITY.json').write_text(json.dumps(observed, indent=2) + '\n', encoding='utf-8')
command = '''{
  :if ([:len [/container/mounts/find where list~"^si9b-"]] != 0) do={ :error "SI9B_MOUNT_STATE_CHANGED" }
  :foreach c in=[/container/find] do={
    :if ([:typeof [:find [:tostr [/container/get $c mountlists]] "si9b-" -1]] != "nil") do={ :error "SI9B_MOUNT_LIST_ALREADY_USED" }
  }
  :local p [/file/find where (name="nvme1/test/data/si9b/ws-si" or name="/nvme1/test/data/si9b/ws-si")]
  :if ([:len $p] != 1) do={ :error "SI9B_SOURCE_NOT_UNIQUE" }
  :if ([/file/get $p type] != "directory") do={ :error "SI9B_SOURCE_NOT_DIRECTORY" }
  ''' + action + '''
  :put ("SI9B_FIRST_MOUNT_ID=" . [:tostr [/container/mounts/find where list="si9b-ws" and dst="/data/si"]])
}
'''
assert [line.strip() for line in command.splitlines() if line.strip().startswith('/')] == [action]
assert all(word not in command for word in ['/container/start', '/remove', '/container/add', '/interface/veth/add', '/container/envs/add', '/set'])
(N / 'U1-first-mount.rsc').write_text(command, encoding='utf-8', newline='\n')
release = {'time':stamp,'status':'RELEASED_USER_SINGLE_FIRST_MOUNT_ONLY','original_source_sha256':hashlib.sha256(raw).hexdigest(),'original_line':64,'literal_action_unchanged':action,'operator_sha256':hashlib.sha256((N/'U1-first-mount.rsc').read_bytes()).hexdigest(),'mutation_count':1,'guards':'No si9b mounts; no container using si9b mount lists; unique existing source directory. The one new definition is unused and references the original prepared source. Current veth/env IDs are observed but this action neither consumes nor changes them.','review':'Root source inspection of original c76 line64, unchanged tuple, finite additional guards from already measured RouterOS syntax; no production mount/list/start. Prior335 does not credit this actual operator result.','next':'User output -> actual mount ID/tuple or exact refusal. No retry; remaining40 mounts and4 stopped adds require separate continuation. HC/start remains HOLD.'}
(N/'ROOT_RELEASE.json').write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; assert not git('status','--porcelain','--','docs/HANDOFF.md')
old=p.read_text(encoding='utf-8')
note=f'\nANSWER {stamp} TO CLAUDE/ROOT: ActualU1 inventory now complete for current partial state: layout16 EACH1; veth ws*196/wsx*197/sbox*198/probe*199; env wsROLE*7/wskROLE*8/wskpublicfixture*9/sboxROLE*A/sboxpublicfixture*B, exact public-value equality MATCH5. bridge/list/host-address/subnet-route counts all0. Original4container IDs/interfaces/env/mount/root/layers unchanged and none consume si9b. Historical abort causeUNKNOWN/no cleanup/adoption byname. Root releases ONLY original c76 line64 first mount definition, literal tupleunchanged, with prefix-zero/no-consumer/unique-directory guards; no veth/env mutation, no container/start, no original01retry. User copyable oneblock outputPENDING; source/evidence D/partial-first-mount-20261112. Remaining40mounts/4stoppedcontainers/actualHC/roles/full6 OPEN.\n\n'
i=old.index('\n',old.index('## Now'))+1
s=old[:i]+note+old[i:]
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P6 Route B rendered RouterOS kit and closed driver protocol |'):
        lines[i]='| P6 Route B rendered RouterOS kit and closed driver protocol | Root dedicated6 / win-naji | Transfer/O0/currentcontinuity/image exactsize retained. PartialU1 current4veth/5env exactIDs and publicvaluesMATCH5; layout16all1/isolation4all0/original4containers unchanged/mount0. HistoricalabortUNKNOWN. Root releases guarded original firstmount tuple only; actualoutputPENDING, no retry/cleanup/role start. Remaining40mounts/4stopped adds/HC/roles/lifecycle/finaltrain/release/whole6 OPEN. |'
s='\n'.join(lines)+'\n'; assert p.read_text(encoding='utf-8')==old; p.write_text(s,encoding='utf-8')
git('add','docs/HANDOFF.md'); git('commit','-m','docs: bind actual partial U1 inventory and release first unused mount'); git('push','origin','main')
print(git('rev-parse','HEAD')); print('FIRST_MOUNT_OPERATOR_SHA256',release['operator_sha256'])
