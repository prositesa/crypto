#!/bin/bash
# review2-sec: sshd -T of 0.1.1 and 0.1.2 (also with the StrictModes=no fallback), diffed.
set -u
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")" || exit 2
D="/c/Program Files/Docker/Docker/resources/bin/docker.exe"
run_T() { # IMAGE EXTRA_OPTS
    "$D" run --rm --platform linux/arm64 --name "review2-sec-T$RANDOM" --entrypoint /bin/sh "$1" -c \
        'ssh-keygen -q -t ed25519 -N "" -f /etc/ssh/keys/ssh_host_ed25519_key >/dev/null && mkdir -p /run/sshd && /usr/sbin/sshd -T '"$2"' -C user=trader,host=laptop,addr=192.168.0.100,laddr=172.31.0.2,lport=22 | sort'
}
run_T trader-vps:0.1.1 "" > logs/sshdT-0.1.1.txt 2>&1
run_T trader-vps:0.1.2 "" > logs/sshdT-0.1.2.txt 2>&1
run_T trader-vps:0.1.2 "-o StrictModes=no" > logs/sshdT-0.1.2-strictno.txt 2>&1
echo "== diff 0.1.1 -> 0.1.2"
diff logs/sshdT-0.1.1.txt logs/sshdT-0.1.2.txt
echo "== diff 0.1.2 -> 0.1.2 with -o StrictModes=no"
diff logs/sshdT-0.1.2.txt logs/sshdT-0.1.2-strictno.txt
echo "== selected keys 0.1.2"
grep -Ei '^(port|listenaddress|hostkey|hostkeyalgorithms|kexalgorithms|ciphers|macs|allowusers|permitrootlogin|authenticationmethods|pubkeyauthentication|pubkeyacceptedalgorithms|authorizedkeysfile|authorizedkeyscommand|authorizedkeyscommanduser|authorizedprincipalsfile|passwordauthentication|kbdinteractiveauthentication|permitemptypasswords|hostbasedauthentication|gssapiauthentication|usepam|strictmodes|permituserenvironment|permituserrc|disableforwarding|allowagentforwarding|allowtcpforwarding|allowstreamlocalforwarding|x11forwarding|permittunnel|gatewayports|permitlisten|permitopen|logingracetime|maxauthtries|maxstartups|maxsessions|clientaliveinterval|clientalivecountmax|loglevel|printmotd|printlastlog|debianbanner|setenv|subsystem|persourcepenalties|persourcepenaltyexemptlist|chrootdirectory|forcecommand|acceptenv|exposeauthinfo|permittty|compression|versionaddendum|banner|rekeylimit|requiredrsasize|pidfile|syslogfacility|logverbose|tcpkeepalive|usedns) ' logs/sshdT-0.1.2.txt
