#!/bin/sh
# Volatile network tuning trial for the R7000. Nothing is written to flash.
# Usage: trial.sh start <profile> <seconds> | revert | status
# The revert timer is armed before the first change. NETOPT_ROOT is for offline tests.
R=${NETOPT_ROOT:-}
D=$R/tmp/net-opt
SERVER=192.0.2.1
WAN=$R/sys/class/net/wan/queues/rx-0/rps_cpus
W5=$R/sys/class/net/eth4/queues/rx-0/rps_cpus
IRQ=$(awk '$NF=="eth4"{sub(":","",$1);print $1;exit}' "$R/proc/interrupts")
AFF=$R/proc/irq/$IRQ/smp_affinity

flow_on() {
    nft -f - <<EOF
add flowtable inet fw4 ft_netopt { hook ingress priority 0; devices = { eth0, wan, br-lan, eth4 }; counter; }
insert rule inet fw4 forward iifname "br-lan" oifname "wan" ip daddr $SERVER tcp dport 5201 ct state established counter flow add @ft_netopt comment "netopt"
EOF
}
# The same flowtable and rule that fw4 creates for flow_offloading=1, but added live.
# No uci change, so nothing can be committed to flash by accident.
flow_all_on() {
    nft -f - <<EOF
add flowtable inet fw4 ft_netopt { hook ingress priority 0; devices = { eth3, eth4, lan1, lan2, lan3, lan4, wan }; counter; }
insert rule inet fw4 forward meta l4proto { tcp, udp } flow add @ft_netopt comment "netopt"
EOF
}
flow_present() { nft list table inet fw4 2>/dev/null | grep -q netopt; }
flow_off() {
    for h in $(nft -a list chain inet fw4 forward 2>/dev/null | awk '/@ft_netopt/{print $NF}'); do
        nft delete rule inet fw4 forward handle "$h"
    done
    nft delete flowtable inet fw4 ft_netopt 2>/dev/null
    ! flow_present
}
revert() {
    [ -f "$D/saved" ] || { echo "nothing to revert"; return 0; }
    read -r wan w5 aff < "$D/saved"
    bad=0
    echo "$wan" > "$WAN"; echo "$w5" > "$W5"; echo "$aff" > "$AFF"
    flow_off || bad=1
    [ "$(cat "$WAN") $(cat "$W5") $(cat "$AFF")" = "$wan $w5 $aff" ] || bad=1
    [ $bad = 0 ] || { echo "REVERT INCOMPLETE"; return 1; }
    rm -f "$D/saved"; echo reverted
}
status() {
    echo "wan_rps=$(cat "$WAN") eth4_rps=$(cat "$W5") eth4_irq=$(cat "$AFF") flow=$(flow_present && echo 1 || echo 0) armed=$([ -f "$D/saved" ] && echo 1 || echo 0)"
}
start() {
    case $1 in
        base)          f=0 wan= w5= aff= ;;
        flow-rps)      f=1 wan=2 w5= aff= ;;
        fw4-rps)       f=2 wan=2 w5= aff= ;;
        flow-irq)      f=1 wan= w5= aff=2 ;;
        flow-irq-rps5) f=1 wan= w5=1 aff=2 ;;
        *) echo "unknown profile"; return 2 ;;
    esac
    case $2 in ''|*[!0-9]*) echo "bad time"; return 2 ;; esac
    [ "$2" -ge 10 ] && [ "$2" -le 300 ] || { echo "time must be 10 to 300"; return 2; }
    [ -n "$IRQ" ] || { echo "no eth4 interrupt"; return 2; }
    mkdir -p "$D"; chmod 700 "$D"
    [ ! -f "$D/saved" ] || { echo "a trial is active"; return 1; }
    # Another test may own these settings.
    if [ "$(cat "$WAN")" != 0 ] || nft list table inet fw4 | grep -q flowtable; then
        echo "settings are not at baseline"; return 1
    fi
    echo "$(cat "$WAN") $(cat "$W5") $(cat "$AFF")" > "$D/saved"
    rm -f "$D/ready"
    id=$(cat "$R/proc/uptime" | cut -d' ' -f1); echo "$id" > "$D/id"
    # A stale timer must not end a later trial, so it checks the id first.
    setsid sh -c "echo ok > '$D/ready'; sleep $2; [ \"\$(cat '$D/id')\" = '$id' ] && sh '$D/trial.sh' revert" </dev/null >"$D/log" 2>&1 &
    n=0; while [ ! -s "$D/ready" ] && [ $n -lt 5 ]; do sleep 1; n=$((n+1)); done
    [ -s "$D/ready" ] && [ -f "$D/trial.sh" ] || { rm -f "$D/saved"; echo "timer not armed"; return 1; }
    rm -f "$D/ready"
    ok=1
    case $f in 1) flow_on || ok=0 ;; 2) flow_all_on || ok=0 ;; esac
    [ -z "$wan" ] || echo "$wan" > "$WAN" || ok=0
    [ -z "$w5" ] || echo "$w5" > "$W5" || ok=0
    [ -z "$aff" ] || echo "$aff" > "$AFF" || ok=0
    [ $ok = 1 ] || { revert; return 1; }
    status
}
case $1 in start) start "$2" "$3" ;; revert) revert ;; status) status ;; *) echo "usage"; exit 2 ;; esac
