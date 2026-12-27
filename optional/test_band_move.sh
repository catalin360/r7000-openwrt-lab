# Offline test of band_move.sh with a fake wl. Usage: sh test_band_move.sh
# Fake state files: <iface>.<client> containing "<seconds> <AUTHORIZED|WAITING>".
cd "$(dirname "$0")" || exit 1
T=$(mktemp -d) || exit 1
bad=0
w() {
    i=$1; c=$2; m=$3
    case $c in
        assoclist) for f in "$T/$i".*; do [ -f "$f" ] && echo "assoclist ${f##*.}"; done ;;
        sta_info) [ -f "$T/$i.$m" ] || return 1; read -r n s <"$T/$i.$m"
            printf '\t idle 0 seconds\n\t in network %s seconds\n\t state: AUTHENTICATED ASSOCIATED %s\n' "$n" "$s" ;;
        deauthenticate) rm "$T/$i.$m" ;;
    esac
}
. ./band_move.sh lib
expect() { # name, then the entries that must remain
    check >/dev/null; got=$(cd "$T" && echo *); want=$2
    [ "$got" = "$want" ] && echo "ok   $1" || { echo "FAIL $1: got '$got' want '$want'"; bad=1; }
    rm -f "$T"/*
}
A=AUTHORIZED
echo "500 $A" >"$T/eth4.A1"; echo "2 $A" >"$T/eth3.A1"; expect "5 to 2.4 drops the 5 GHz entry" "eth3.A1"
echo "500 $A" >"$T/eth3.A1"; echo "2 $A" >"$T/eth4.A1"; expect "2.4 to 5 drops the 2.4 GHz entry" "eth4.A1"
echo "500 $A" >"$T/eth4.A1"; echo "2 WAITING" >"$T/eth3.A1"; expect "key exchange not finished: wait" "eth3.A1 eth4.A1"
echo "5 $A" >"$T/eth4.A1"; echo "5 $A" >"$T/eth3.A1"; expect "same age: wait" "eth3.A1 eth4.A1"
echo "500 $A" >"$T/eth4.A1"; echo "2 $A" >"$T/eth3.B2"; expect "two different clients are untouched" "eth3.B2 eth4.A1"
echo "9 $A" >"$T/eth3.A11"; echo "90 $A" >"$T/eth4.A1"; expect "similar addresses are not mixed" "eth3.A11 eth4.A1"
echo "9 $A" >"$T/eth3.A1"; echo "90 $A" >"$T/eth4.A1"; echo "700 $A" >"$T/eth3.J3"; expect "third client stays" "eth3.A1 eth3.J3"
expect "no clients" "*"
rmdir "$T"; exit $bad
