#!/bin/sh
# Volatile test on the R7000: does taking one client out of the acceleration stop the 5 GHz resets?
# Usage: exclude-test.sh check|run|restore <client IPv4>
# Waits up to 25 min for the first download, then changes profile after each one. Nothing is
# changed before the first download ends. A separate timer restores the rule 10 min after that start.
D=/tmp/r7000-extest
IP=${2:-}
case $IP in ''|*[!0-9.]*) echo "bad address" >&2; exit 2 ;; esac
FLOW='meta l4proto { tcp, udp } flow add @ft_r7000 comment "r7000-netopt"'
rule() { nft -a list chain inet fw4 forward | grep '@ft_r7000'; }
handle() { rule | awk '{print $NF; exit}'; }
swap() { h=$(handle); [ -n "$h" ] && nft replace rule inet fw4 forward handle "$h" $1 $FLOW; }
profile() { rule | grep -q "!= $IP" && echo exclude || echo on; }
set_profile() {
    [ "$(profile)" = "$1" ] && return
    if [ "$1" = exclude ]; then swap "ip saddr != $IP ip daddr != $IP"; else swap ""; fi
}
up() { cut -d. -f1 /proc/uptime; }
rx() { cat /sys/class/net/wan/statistics/rx_bytes; }
case $1 in
restore) set_profile on; exit ;;
check)
    [ -n "$(handle)" ] || { echo "acceleration is not active" >&2; exit 1; }
    trap 'set_profile on' EXIT
    set_profile exclude; echo "during: $(profile)"; rule
    set_profile on; echo "after: $(profile)"; rule; exit ;;
run) ;;
*) exit 2 ;;
esac
[ -n "$(handle)" ] && [ "$(profile)" = on ] || exit 1
mkdir "$D" || exit 1
trap 'set_profile on; echo "end $(up) $(profile)" >> $D/log; touch $D/done' EXIT
trap 'exit 1' INT TERM HUP
echo "ready $(up)" > $D/log
stop=$(( $(up) + 1500 )); n=0; busy=0; quiet=0; fast=0; a=$(rx)
for next in exclude exclude on on exclude last; do
    n=$((n+1))
    while :; do
        [ "$(up)" -lt "$stop" ] || { echo timeout >> $D/log; exit 1; }
        sleep 1; b=$(rx); m=$(( (b - a) / 125000 )); a=$b
        if [ $busy = 0 ]; then
            [ $m -gt 80 ] && fast=$((fast+1)) || fast=0
            [ $fast -ge 3 ] || continue
            busy=1; quiet=0; seen=0
            if [ $n = 1 ]; then
                stop=$(( $(up) + 600 ))
                setsid sh -c "sleep 600; sh $0 restore $IP" </dev/null >/dev/null 2>&1 &
            fi
            echo "start $n $(profile) $(up)" >> $D/log
        else
            seen=$((seen+1))
            [ $seen = 10 ] && echo "flows $n offloaded=$(grep "src=$IP " /proc/net/nf_conntrack | grep 'dport=5201 ' | grep -c OFFLOAD)" >> $D/log
            [ $m -lt 30 ] && quiet=$((quiet+1)) || quiet=0
            [ $quiet -ge 3 ] || continue
            busy=0; fast=0
            echo "stop $n $(profile) $(up)" >> $D/log
            [ $next = last ] || set_profile $next
            break
        fi
    done
done
