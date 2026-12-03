# shellcheck shell=sh
# AUTOSTART-SERVICES-20261123: this block is inserted after sshd starts in the
# pinned 0.1.2 entrypoint. Drop privileges before opening trader-owned paths,
# including the log. A missing or failed service must not block SSH or shutdown.
if [ -z "$STOP_SIGNAL" ]; then
    # shellcheck disable=SC2016 -- Expansion belongs to the privilege-dropped shell.
    as_trader env --default-signal=INT,QUIT /bin/sh -c '
        umask 077
        exec >>/data/boot.log 2>&1
        printf "%s\n" "starting recorder and history services as trader"
        for service in /data/recorder/start-recorder.sh /data/archive/start-venues.sh; do
            (
                if [ ! -x "$service" ]; then
                    printf "service unavailable: %s\n" "$service"
                elif "$service"; then
                    printf "service start returned: %s\n" "$service"
                else
                    service_rc=$?
                    printf "service start failed (%s): %s\n" "$service_rc" "$service"
                fi
            ) &
        done
        wait
    ' &
fi
