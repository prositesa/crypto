from pathlib import Path
import datetime
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind/u0-9d92eeda/LOG_CAPACITY_PROPOSAL.json'
assert not out.exists()
proposal = {
    'status': 'CONCRETE_USER_APPROVAL_PENDING_NO_COMMAND_EXECUTED',
    'utc': datetime.datetime.now(datetime.UTC).isoformat(),
    'actual_current': {'action': 'memory', 'target': 'memory', 'lines': 1000, 'stop_on_full': False, 'count': 1000},
    'required_lines': 4096,
    'source': 'KIT-SI9-ROUTE-B.md P-ROS12 keeps floor4096 and says No log setting is changed. Request specific user amendment for only existing action capacity.',
    'official_reference': 'https://help.mikrotik.com/docs/spaces/ROS/pages/328094/Log',
    'scope': 'User preserves current log to an NVMe text file, then changes ONLY existing action memory capacity1000 to4096 and verifies. Topics/destinations unchanged. No Root execution/role ACK/deploy/transport.',
    'preservation': 'Memory resize retention is NOT assumed. Require confirmed nonempty local log snapshot before resize. Snapshot stays on router, never read its contents into chat or Git.',
    'commands_in_order_after_user_approval': [
        ':put [:len [/file/find where (name="nvme1/si9b-pre-log-9d92eeda.txt" or name="nvme1/si9b-pre-log-9d92eeda")]]',
        '/log/print file=nvme1/si9b-pre-log-9d92eeda',
        '/file/print detail where name="nvme1/si9b-pre-log-9d92eeda.txt"',
        '{ :local a [/system/logging/action/find where name="memory" and target="memory"]; :if ([:len $a] != 1) do={ :error "SI9B_LOG_ACTION_NOT_UNIQUE" }; :if ([/system/logging/action/get $a memory-lines] != 1000) do={ :error "SI9B_LOG_CAPACITY_CHANGED" }; /system/logging/action/set $a memory-lines=4096 }',
        '/system/logging/action/print detail where name="memory"',
        '/system/logging/print'
    ],
    'stop_rules': ['Collision preserves existing file and stops', 'Missing/empty snapshot stops BEFORE resize', 'Any error stops', 'Actual4096/no-stop-on-full and existing rules requalified before HOLD can close'],
    'restoration': 'No automatic shrink or clear. Later rollback only by user after preservation.',
    'authoring_failure': 'An earlier PowerShell inline Python quoting attempt failed at parsing BEFORE any file or RouterOS mutation. This standalone source preserves literal RouterOS dollar signs and quotes; py_compile first.'
}
out.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(hashlib.sha256(out.read_bytes()).hexdigest())
