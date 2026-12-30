#!/bin/sh
# 4 parallel downloads/uploads for $2 s through the router. dl.sh down|up <s>. Prints Mbps, transferred and HTTP codes.
case $1 in down|up) ;; *) exit 2 ;; esac
case $2 in ''|*[!0-9]*) exit 2 ;; esac
[ "$2" -ge 1 ] && [ "$2" -le 30 ] || exit 2
s=$2; T=$(mktemp -d) || exit 1; O=$(cygpath -m "$T"); a=$(date +%s%N)
[ $1 = up ] && head -c 60000000 /dev/zero >$T/z
for i in 1 2 3 4; do
 if [ $1 = down ]; then curl -s -4 -m $s -w "%{size_download} %{http_code}\n" -o NUL "https://speed.cloudflare.com/__down?bytes=99000000" >$T/$i &
 else curl -s -4 -m $s -o NUL -w '%{size_upload} %{http_code}\n' --data-binary @"$O/z" https://speed.cloudflare.com/__up >$T/$i & fi
done; wait; b=$(date +%s%N)
cat $T/[1-4] | awk -v ns=$((b-a)) -v m=$1 '{t+=$1;c=c" "$2}END{printf "%s %.0f Mbps %.1fs codes%s\n",m,t*8000/ns,ns/1e9,c}'
rm -rf "$T"
