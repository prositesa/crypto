$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class OwnedPeerV3Handle {
 [DllImport("kernel32.dll", SetLastError=true)] public static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
 [DllImport("kernel32.dll", SetLastError=true)] public static extern bool GetProcessTimes(IntPtr h, out long creation, out long exit, out long kernel, out long user);
 [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool QueryFullProcessImageName(IntPtr h, uint flags, StringBuilder name, ref int size);
 [DllImport("kernel32.dll", SetLastError=true)] public static extern bool TerminateProcess(IntPtr h, uint code);
 [DllImport("kernel32.dll", SetLastError=true)] public static extern uint WaitForSingleObject(IntPtr h, uint ms);
 [DllImport("kernel32.dll", SetLastError=true)] public static extern bool CloseHandle(IntPtr h);
}
"@
$taskPid = 206988
$taskExpectedCommand = 'C:\Python314\python.exe -I -B -X utf8 C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\p5-native-order-machine-20261106\source-ready-v2\native-peer-driver-v3\run_peer_checked.py'
$taskExpectedCreation = '2026-11-06T16:31:28.510811Z'
$taskBase = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/native-peer-driver-v3/P5-E2-NATIVE-PEER5-X86-V3'
$taskRaw = Join-Path $taskBase 'raw.log'
$taskProofPath = 'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/sbox-role-installed-cohort-20261106/PEER_QUEUE_OWNED_TERMINATION.json'
$taskProof = [ordered]@{ status='REVALIDATING_ONLY'; owned_pid=$taskPid; only_driver_targeted=$true; parent_not_targeted=210704; expected_command=$taskExpectedCommand; expected_creation_utc=$taskExpectedCreation; scope='Root explicit single owned unstarted queue termination; no other gate/container/process action' }
$taskHandle = [OwnedPeerV3Handle]::OpenProcess(0x101001,$false,$taskPid)
if ($taskHandle -eq [IntPtr]::Zero) { throw 'Owned driver handle unavailable; no termination performed' }
try {
 if ([OwnedPeerV3Handle]::WaitForSingleObject($taskHandle,0) -ne 258) { throw 'Owned driver already exited; no termination performed' }
 $taskCreation = 0L; $taskExit=0L; $taskKernel=0L; $taskUser=0L
 if (-not [OwnedPeerV3Handle]::GetProcessTimes($taskHandle,[ref]$taskCreation,[ref]$taskExit,[ref]$taskKernel,[ref]$taskUser)) { throw 'Native creation identity unavailable' }
 $taskNativeCreation = [DateTime]::FromFileTimeUtc($taskCreation).ToString('yyyy-MM-ddTHH:mm:ss.ffffffZ')
 if ($taskNativeCreation -cne $taskExpectedCreation) { throw 'Native process creation differs; no termination performed' }
 $taskImage = [System.Text.StringBuilder]::new(1024); $taskImageLength=1024
 if (-not [OwnedPeerV3Handle]::QueryFullProcessImageName($taskHandle,0,$taskImage,[ref]$taskImageLength)) { throw 'Native process image unavailable' }
 if ($taskImage.ToString() -ine 'C:\Python314\python.exe') { throw 'Native process image differs; no termination performed' }
 $taskCurrent = Get-CimInstance Win32_Process -Filter "ProcessId=$taskPid"
 if ($null -eq $taskCurrent -or $taskCurrent.CommandLine -cne $taskExpectedCommand -or $taskCurrent.ParentProcessId -ne 210704) { throw 'Current command/parent differs; no termination performed' }
 if ($taskCurrent.CreationDate.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.ffffffZ') -cne $taskExpectedCreation) { throw 'Current creation differs; no termination performed' }
 $taskOwnCids = @(& docker ps -aq --filter 'label=trader.linux-gate.label=P5-E2-NATIVE-PEER5-X86-V3')
 if ($LASTEXITCODE -ne 0) { throw 'Owned container query failed; no termination performed' }
 $taskChildren = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$taskPid")
 if ((Test-Path -LiteralPath $taskRaw) -or $taskOwnCids.Count -ne 0 -or $taskChildren.Count -ne 0) { throw 'Queue state advanced; no termination performed' }
 if ([OwnedPeerV3Handle]::WaitForSingleObject($taskHandle,0) -ne 258) { throw 'Driver exited during revalidation; no termination performed' }
 $taskProof.native_creation_filetime=$taskCreation; $taskProof.native_image=$taskImage.ToString(); $taskProof.before_raw_absent=$true; $taskProof.before_owned_cids=@(); $taskProof.before_children=@()
 if (-not [OwnedPeerV3Handle]::TerminateProcess($taskHandle,125)) { throw 'Owned handle termination failed' }
 $taskProof.termination_requested=$true
 $taskWait = [OwnedPeerV3Handle]::WaitForSingleObject($taskHandle,5000)
 $taskProof.original_handle_signalled=($taskWait -eq 0)
 $taskProof.after_pid_present=($null -ne (Get-CimInstance Win32_Process -Filter "ProcessId=$taskPid"))
 $taskProof.after_raw_exists=(Test-Path -LiteralPath $taskRaw)
 $taskAfterCids = @(& docker ps -aq --filter 'label=trader.linux-gate.label=P5-E2-NATIVE-PEER5-X86-V3')
 if ($LASTEXITCODE -ne 0) { throw 'Post owned container query failed' }
 $taskProof.after_owned_cids=$taskAfterCids
 $taskProof.status=if ($taskWait -eq 0 -and -not $taskProof.after_pid_present -and -not $taskProof.after_raw_exists -and $taskAfterCids.Count -eq 0) { 'STOPPED_OWNED_QUEUE_UNRUN_SOURCE_CHECK_PENDING' } else { 'STOPPED_OWNED_QUEUE_POSTSTATE_PARTIAL_UNKNOWN' }
} finally {
 $taskProof.handle_closed=[OwnedPeerV3Handle]::CloseHandle($taskHandle)
 [System.IO.File]::WriteAllText($taskProofPath,($taskProof | ConvertTo-Json -Depth 5),[System.Text.UTF8Encoding]::new($false))
}
$taskProof | ConvertTo-Json -Depth 5