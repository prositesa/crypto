/system/script add name="start-trader" policy=read,write,test,password,sensitive \
    dont-require-permissions=no source="/log info \"policy=none inside a string\""
/system script
add name=watch policy=read,test source={
    /log info "tick"
}
set [find where name=watch] comment="no source here"
/system/scheduler add name=watch-every-minute interval=00:01:00 on-event=watch
# RouterOS 7.25.1, build 1.2.3.4.5, bridge AA:BB:CC:DD:EE:FF, digest 0a1b2c3d0a1b2c3d0a1b2c3d0a1b2c3d0a1b2c3d0a1b2c3d0a1b2c3d0a1b2c3d
/file print
/file/remove [find where name="flash/old-export.rsc"]
/file print where name~"nvme10"
:if ([:len [/disk find where slot="nvme1"]] = 0) do={ /log error "nvme1 is missing" }
/log info "see /file later: nvme1 untouched; never use show-sensitive-like flags"
/tool/e-mail set tls=starttls password=$mailPassword
/tool/e-mail/send to=$alertTo subject="CRITICAL queued@$n"
:global alertToken
:local password ""
:local tokenState "idle"
# set password=<the second app password> by hand; password=[:tostr $entered] also passes
/container/add name="trader-sbox" file=nvme1/trader-sbox.tar root-dir=nvme1/sbox/root \
    start-on-boot=no restart-policy=on-failure logging=yes
/container add name=trader-workshop root-dir=nvme1/workshop/root start-on-boot="no" \
    restart-policy=on-failure
/container/add name=trader-vps root-dir=nvme1/vps/root2 start-on-boot=no
/container/set [find where name=trader-vps] memory-high=5G
/container/mounts/add name=sbox-data src=/nvme1/sbox/data dst=/data
/container/envs/add list=sbox key=HOSTNAME value=trader-sbox
/container mounts
add name=workshop-data src=/nvme1/sbox/data dst=/data
/container envs add list=workshop key=HOSTNAME value=trader-workshop
/export show-sensitive
