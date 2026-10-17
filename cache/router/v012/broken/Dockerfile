# Throwaway "broken" images for the StrictModes tests (never exported): a trader-vps image with
# owners and modes made wrong in one more layer, the way RouterOS's own extraction left /etc/ssh
# on the router. BASE is a local tag; BREAK is a shell command run as root in that layer.
ARG BASE
FROM ${BASE}
ARG BREAK
RUN /bin/sh -c 'set -eux; eval "$BREAK"; stat -c "%n %u:%g %a" / /etc /etc/ssh /etc/ssh/authorized_keys /run/sshd'
