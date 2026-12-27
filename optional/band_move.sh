#!/bin/sh
# Drops a client's old entry when the same address is authorized on the other radio.
# Changes no settings and writes nothing to flash. Stop: rm /tmp/band_move.run
# LIMIT: seconds to run (default 3600, 0 = no limit, used by the boot service).
# It can only match clients that use ONE address on both networks. Phones that use a
# different private address per network look like two clients and are left alone.
RUN=${RUN:-/tmp/band_move.run}
LIMIT=${LIMIT:-3600}
type w >/dev/null 2>&1 || {
    until [ -f /tmp/radio/ready ]; do sleep 3; done    # created by the radio loader
    cd /tmp/radio || exit 1
    export LD_LIBRARY_PATH="$PWD/userspace/uclibc-compat:$PWD/vendor/libshared:$PWD/vendor/libnvram"
    w() { i=$1; shift; /lib/ld-musl-arm.so.1 userspace/uclibc-compat/wl -i "$i" "$@"; }
}
say() { echo "band_move: $(cut -d' ' -f1 /proc/uptime) $*"; }

# "<seconds in network> <authorized 0|1>" for one client on one radio, empty if it is gone
info() {
    w "$1" sta_info "$2" 2>/dev/null | awk '/in network/{n=$3} /state:/{a=/(^|[[:space:]])AUTHORIZED([[:space:]]|$)/} END{if(n!="")print n, a+0}'
}

# One-line description of an entry, for the log
state() {
    w "$1" sta_info "$2" 2>/dev/null | awk '/idle/{i=$2} /in network/{n=$3} /state:/{s=$0; sub(/.*state: */,"",s)} END{print (n=="")?"gone":"idle " i " net " n " " s}'
}

check() {
    five=$(w eth4 assoclist | awk '{print $2}')
    for mac in $(w eth3 assoclist | awk '{print $2}'); do
        case " $(echo $five) " in *" $mac "*) ;; *) continue ;; esac
        a=$(info eth3 "$mac"); b=$(info eth4 "$mac")
        [ -n "$a" ] && [ -n "$b" ] || continue
        # The entry with the shorter time in network is where the client is now.
        if [ "${a% *}" -lt "${b% *}" ]; then new=eth3 old=eth4 auth=${a#* }
        elif [ "${b% *}" -lt "${a% *}" ]; then new=eth4 old=eth3 auth=${b#* }
        else continue; fi               # same age: undecided, look again next time
        [ "$auth" = 1 ] || continue     # let the new connection finish its key exchange first
        before=$(state "$old" "$mac")
        if w "$old" deauthenticate "$mac" >/dev/null 2>&1; then say "moved to $new, old entry on $old dropped (before: $before; right after: $(state "$old" "$mac"))"
        else say "drop on $old failed"; fi
    done
}

[ "${1:-}" = lib ] || {
    echo $$ >"$RUN"
    say "started"
    end=$(( $(cut -d. -f1 /proc/uptime) + LIMIT ))
    while [ "$(cat "$RUN" 2>/dev/null)" = $$ ]; do
        [ "$LIMIT" = 0 ] || [ "$(cut -d. -f1 /proc/uptime)" -lt "$end" ] || break
        [ ! -f /tmp/radio/ready ] || check
        sleep 1
    done
    [ "$(cat "$RUN" 2>/dev/null)" != $$ ] || rm -f "$RUN"
    say "stopped"
}
