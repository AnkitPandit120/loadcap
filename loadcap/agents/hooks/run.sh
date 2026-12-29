# The plugin's hook starts here: /bin/sh run.sh pre_tool_use.py claude|codex, or: run.sh gemini.py
#
# Which python3? The agent runs its hooks outside the sandbox it puts around commands, and PATH often begins with a
# project's own .venv/bin, where a command inside the sandbox can write. So the system's folders come first, and from PATH
# only a folder that is neither in the current one nor a temporary one. Fails open: no Python, no output, exit status 0.
hooks=${0%/*}
script=$1
[ $# -gt 0 ] && shift
case $script in pre_tool_use.py | gemini.py) ;; *) exit 0 ;; esac
[ -f "$hooks/$script" ] || exit 0

try() {
    [ -x "$1/python3" ] || return
    # (without Apple's command line tools, this one would only open a window that offers them)
    [ "$1" = /usr/bin ] && [ -x /usr/bin/xcode-select ] && ! /usr/bin/xcode-select -p >/dev/null 2>&1 && return
    exec "$1/python3" -S -E -B "$hooks/$script" "$agent" 2>/dev/null
}

agent=${1:-}
for dir in /opt/homebrew/bin /usr/local/bin /usr/bin; do try "$dir"; done

here=$(pwd -P)
set -f
IFS=:
for dir in $PATH; do
    case $dir in /*) dir=$(cd "$dir" 2>/dev/null && pwd -P) || continue ;; *) continue ;; esac
    case $dir/ in "$here"/* | "$PWD"/* | /tmp/* | /private/* | /var/* | "${TMPDIR:-/tmp}"/*) continue ;; esac
    try "$dir"
done
exit 0
