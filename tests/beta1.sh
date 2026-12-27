#!/bin/sh
# Run against the patched source tree. No router commands are executed.
set -eu
src=${1:?pass the patched source directory}
loader=$src/files/usr/lib/broadcom-wl/r7000-ro4
init=$src/files/etc/init.d/r7000-ro4
sh -n "$loader"
sh -n "$init"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
sed -n '/# Enable new TX Block Ack/,/^    fi$/p' "$loader" > "$d/feature"
test -s "$d/feature"
logger() { echo "$*" >> "$d/messages"; }
w() {
    echo "$*" >> "$d/calls"
    case "$*" in
        'ampdu_tid 6 1') test "$result" = ok ;;
        'ampdu_tid 6') echo 'AMPDU for tid 6: 1' ;;
        *) exit 2 ;;
    esac
}
result=ok
iface=eth3
. "$d/feature"
test ! -e "$d/calls"
iface=eth4
. "$d/feature"
test "$(wc -l < "$d/calls")" -eq 2
grep -q enabled "$d/messages"
result=fail
. "$d/feature"
grep -q 'setup failed' "$d/messages"
# Test boot recovery with the real boot function and mocked start/reboot.
sed -n '/^boot() {/,/^}/p' "$init" | sed "s|/opt/r7000/ro4|$d|g;s|/tmp/radio|$d|g;s|/tmp/r7000-ro4.log|$d/start.log|g" > "$d/boot"
. "$d/boot"
dmesg() { :; }
sync() { :; }
reboot() { echo reboot >> "$d/reboots"; }
start() { touch "$d/starting"; }
touch "$d/start.log"
boot
boot
test "$(wc -l < "$d/reboots")" -eq 1
echo 'Beta 1 startup checks passed'
