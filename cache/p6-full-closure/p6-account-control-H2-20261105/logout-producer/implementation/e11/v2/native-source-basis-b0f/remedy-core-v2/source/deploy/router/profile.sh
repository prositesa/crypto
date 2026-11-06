# /etc/profile.d/trader-vps.sh (deploy/router/profile.sh): environment of login shells.
# Debian's /etc/profile resets PATH, so the user's own tool directory is put back here. npm
# installs "global" tools (the AI CLIs, later) into the persistent home: trader is not root.
export TZ=UTC
export LANG=C.UTF-8
export PYTHONUTF8=1
export NPM_CONFIG_PREFIX="$HOME/.local"
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) PATH="$HOME/.local/bin:$PATH" ;;
esac
export PATH
