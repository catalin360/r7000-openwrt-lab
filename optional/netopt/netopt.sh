#!/bin/sh
# Keeps the validated network profile active on the R7000: software flowtable for all
# routed TCP/UDP plus receive steering of WAN to CPU1.
# Usage: netopt.sh run | once | stop | status | set <off|balanced>
# The chosen mode is kept across reboots.
# A loop is used because three things undo the settings: a firewall reload, OpenWrt's
# packet steering (every interface event) and radios that join the bridge late.
# NETOPT_ROOT is for offline tests.
R=${NETOPT_ROOT:-}
RUN=$R/tmp/r7000-netopt
CONF=$R/opt/r7000/netopt.mode
WAN=$R/sys/class/net/wan/queues/rx-0/rps_cpus
umask 077
mkdir -p "$RUN"

put() { printf '%s\n' "$2" > "$1.new" && mv "$1.new" "$1"; }
saved_mode() { [ "$(cat "$CONF" 2>/dev/null)" = balanced ] && echo balanced || echo off; }
rules() { nft -a list chain inet fw4 forward 2>/dev/null; }
active() { rules | grep -q '@ft_r7000'; }
# LuCI's own offload option creates a flowtable named ft. The kernel refuses two flowtables
# on one device, so the firewall could not load while ours exists.
luci_offload() { [ "$(uci -q get firewall.@defaults[0].flow_offloading)" = 1 ]; }
conflict() { luci_offload || nft list table inet fw4 2>/dev/null | grep -q 'flowtable ft {'; }
ready() { [ -f "$R/tmp/radio/ready" ] && [ -e "$WAN" ]; }

on() {
    if ! active; then
        devs=
        for d in eth3 eth4 lan1 lan2 lan3 lan4 wan; do
            [ -e "$R/sys/class/net/$d" ] && devs="$devs${devs:+, }$d"
        done
        nft -f - <<EOF || return 1
add flowtable inet fw4 ft_r7000 { hook ingress priority 0; devices = { $devs }; counter; }
insert rule inet fw4 forward meta l4proto { tcp, udp } flow add @ft_r7000 comment "r7000-netopt"
EOF
    fi
    now=$(cat "$WAN")
    [ "$now" = 2 ] && return
    [ -f "$RUN/rps" ] || put "$RUN/rps" "$now"
    echo 2 > "$WAN"
}
off() {
    for h in $(rules | awk '/@ft_r7000/{print $NF}'); do
        nft delete rule inet fw4 forward handle "$h"
    done
    if nft list table inet fw4 2>/dev/null | grep -q 'flowtable ft_r7000 {'; then
        nft delete flowtable inet fw4 ft_r7000
    fi
    if [ -f "$RUN/rps" ]; then
        cat "$RUN/rps" > "$WAN" && rm -f "$RUN/rps"
    fi
}
once() {
    if [ "$(saved_mode)" = balanced ] && ready && ! conflict; then on; return; fi
    was=0; active && was=1
    off
    # The firewall reload that enabled LuCI's option failed because of ours. Repeat it.
    if [ $was = 1 ] && luci_offload; then fw4 -q reload; fi
}
status() {
    b() { "$@" && echo true || echo false; }
    printf '{"mode":"%s","active":%s,"ready":%s,"conflict":%s,"wan_rps":"%s"}\n' \
        "$(saved_mode)" "$(b active)" "$(b ready)" "$(b conflict)" "$(cat "$WAN" 2>/dev/null)"
}
case ${1:-} in
    run) trap 'off; exit 0' INT TERM
         while :; do once; sleep 5 & wait $!; done ;;
    once) once ;;
    stop) off ;;
    status) status ;;
    set) case ${2:-} in
            off|balanced) put "$CONF" "$2" && sync ;;
            *) echo "bad mode" >&2; exit 2 ;;
         esac ;;
    *) echo "Usage: $0 run|once|stop|status|set off|balanced" >&2; exit 2 ;;
esac
