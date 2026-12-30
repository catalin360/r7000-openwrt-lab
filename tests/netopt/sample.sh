#!/bin/sh
# Read-only counters. No wl calls. Usage: sample.sh <seconds>
hw() { ethtool -S wan | awk '/RxDiscarded/{print "wan_discard",$2}'; ethtool -S eth0 | awk '/p05_(Tx|Rx)PausePkts/{sub(":","",$1);print $1,$2}'
    echo offloaded $(grep -c OFFLOAD /proc/net/nf_conntrack); }
hw | sed 's/^/before /'
n=0
while [ $n -le "$1" ]; do
    awk '
        FILENAME=="/proc/uptime"{t=$1}
        FILENAME=="/proc/stat"&&/^cpu[01] /{b=0;for(i=2;i<=9;i++)b+=$i;c=c" "b" "($5+$6)}
        FILENAME=="/proc/net/softnet_stat"{d=d" "$2}
        FILENAME=="/proc/net/dev"&&/^ *(wan|eth4):/{sub(":"," ");e=e" "$2" "$3" "$10" "$11}
        END{print "s",t c d e}' /proc/uptime /proc/stat /proc/net/softnet_stat /proc/net/dev
    n=$((n+1)); sleep 1
done
hw | sed 's/^/after /'
