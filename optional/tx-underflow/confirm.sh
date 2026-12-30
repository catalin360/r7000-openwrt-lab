#!/bin/sh
# Laptop side: waits for the restarted router, checks it, confirms the first start only if healthy.
set -eu
[ "$#" = 2 ] || { echo "Usage: confirm.sh ssh-alias previous-boot-id" >&2; exit 2; }
alias_name=$1
case "$alias_name" in ''|-*|*[!A-Za-z0-9_.-]*) exit 2 ;; esac
remote() { ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 -o ServerAliveInterval=5 -o ServerAliveCountMax=2 "$alias_name" "$1"; }
old=$2
echo "$old" | grep -Eq '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$' || exit 2
end=$(($(date +%s) + 900))
while [ $(date +%s) -lt $end ]; do
    out=$(remote 'cat /proc/sys/kernel/random/boot_id; sh /opt/r7000/driver/driver.sh status; echo uf=$(cat /sys/module/wl/parameters/uf_guard 2>/dev/null); [ -f /tmp/radio/ready ] && echo ready; ping -c2 -W2 1.1.1.1 >/dev/null 2>&1 && echo net; dmesg | grep -cE "BIG-hammer|Oops|BUG:" | sed "s/^/faults=/"; cut -d. -f1 /proc/uptime' 2>&1) || { sleep 5; continue; }
    echo "$(date +%T) $(echo "$out" | tr '\n' '|')"
    new=$(printf '%s\n' "$out" | head -n 1)
    if [ "$new" = "$old" ] || ! echo "$new" | grep -Eq '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'; then sleep 5; continue; fi
    if echo "$out" | grep -qx faults=0 && echo "$out" | grep -qx 'driver: new' && echo "$out" | grep -qx uf=1 && echo "$out" | grep -qx ready && echo "$out" | grep -qx net; then
        remote "test \"\$(cat /proc/sys/kernel/random/boot_id)\" = '$new' && touch /tmp/r7000-driver.ok" && echo "$(date +%T) CONFIRMED" && exit 0
    fi
    sleep 5
done
echo "NOT CONFIRMED"; exit 1
