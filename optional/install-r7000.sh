#!/bin/sh
# Fresh installation on the original R7000 lab image. Run over wired SSH.
set -eu
umask 077
fail() { echo "$*" >&2; exit 1; }
mode=${1:-}
source=${2:-}
case "$mode" in --check|--install) ;; *) fail "Usage: sh $0 --check|--install SOURCE" ;; esac
[ "$(id -u)" = 0 ] || fail "Run as root"
[ "$(cat /tmp/sysinfo/board_name)" = netgear,r7000 ] || fail "Wrong board"
[ "$(uname -r)" = 6.12.122 ] || fail "Wrong kernel"
grep -qx "DISTRIB_REVISION='r33553-be3d18fc70'" /etc/openwrt_release || fail "Wrong build"
for d in 0000:01:00.0 0001:01:00.0; do
    [ "$(cat /sys/bus/pci/devices/$d/device)" = 0x4360 ] || fail "Wrong radio"
done
test -f /www/cgi-bin/luci && command -v ucode >/dev/null || fail "LuCI and ucode required"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
ref=64247681bb2c1c98a884ab3c1be3d6ca1a810204
base=https://raw.githubusercontent.com/catalin360/r7000-openwrt-lab/$ref/optional
fetch() { wget -q -O "${1##*/}" "$base/$1" || fail "Download failed: $1"; }
for f in init r7000-ro4 r7000-wifi.uc wifi.js acl.json menu.json; do fetch "luci-wifi/$f"; done
fetch band_move.sh
fetch r7000-bandmove.init
cat >checks <<'EOF'
948ecf36fb2924e98c9e88fb2b3080755418ff219f4d02493e9fd3ffdc4814f7  init
604d91a041ca52d5ceb06ed16f9779318c5b107c182bebd7254022adbc1a4960  r7000-ro4
7752022614b12ec9aca83271cea040e12356220d038f41010d11169d4829749d  r7000-wifi.uc
26462f914751578c6412e0365a7fc521d0076c8acfb59180c7531ce1831fecdb  wifi.js
57b5c70355d2fbaf757e453db431e40c1d51a2998eefe3a343122c3aef6ff098  acl.json
068aaa5094c257e0618595b892df5aa9611bcad3efe1bc7ceeb7eb161c3fe222  menu.json
b2223c3aa2c31e0b9c7ee436cb3de229459d933cb322b39fc3b72320e5dd44ab  band_move.sh
d8a40cf395593c09515170a29951eb4df5111df6b24f403c2927eac55d0b15f1  r7000-bandmove.init
EOF
sha256sum -c checks
for f in r7000-ro4 init band_move.sh r7000-bandmove.init; do sh -n "$f"; done
ucode -c -o backend r7000-wifi.uc
mkdir ro4
cd ro4
cat >SHA256SUMS <<'EOF'
549652be6b9e07e36fd63d346fd91ffa881ea61dd7d2a0c17643fcf459aa57d3  wl.ko
60071696c0891fb4b1062d80a2cf322da7d2052183cf810198cd4d9a0441d0d3  libnvram-lab.so
9f686279bcbe96c2ad62adeac7f7aeac1d691dd232da1f6fb70456488470e797  radio-tools.tgz
EOF
for f in wl.ko libnvram-lab.so radio-tools.tgz; do
    case "$source" in
        local) cp "/opt/r7000/ro4/$f" "$f" ;;
        /*) cp "$source/$f" "$f" ;;
        ''|*[!0-9.]*) fail "Provide an IPv4 source, local or an absolute directory" ;;
        *) ssh -T -o StrictHostKeyChecking=yes "root@$source" "cat /opt/r7000/ro4/$f" >"$f" ;;
    esac
done
sha256sum -c SHA256SUMS
cd ..
[ "$mode" = --install ] || { echo "Files verified. Installation eligibility not tested. No changes made."; exit 0; }
grep -q '^root:[^!:*]' /etc/shadow || fail "Set a router admin password first"
[ -d /sys/class/net/br-lan/bridge ] || fail "Missing LAN bridge"
[ "$(df -k /overlay | awk 'END { print $4 }')" -gt 8500 ] || fail "Insufficient overlay space"
b=/opt/r7000/ro4
for f in "$b" /tmp/radio /tmp/qbundle /sys/module/wl /sys/class/net/eth3 /sys/class/net/eth4; do
    [ ! -e "$f" ] || fail "Needs a fresh cold installation, found $f"
done
paths() {
    "$1" init /etc/init.d/r7000-ro4 755
    "$1" r7000-ro4 /usr/lib/broadcom-wl/r7000-ro4 755
    "$1" r7000-wifi.uc /usr/share/rpcd/ucode/r7000-wifi.uc 644
    "$1" wifi.js /www/luci-static/resources/view/r7000/wifi.js 644
    "$1" menu.json /usr/share/luci/menu.d/luci-app-r7000-wifi.json 644
    "$1" acl.json /usr/share/rpcd/acl.d/luci-app-r7000-wifi.json 644
    "$1" band_move.sh /opt/r7000/band_move.sh 755
    "$1" r7000-bandmove.init /etc/init.d/r7000-bandmove 755
}
absent() { [ ! -e "$2" ] || fail "Already present: $2"; }
paths absent
export LC_ALL=C
printf 'Wi-Fi name for both bands: '
IFS= read -r name </dev/tty
case "$name" in ''|-*|' '*|*' '|*[![:print:]]*) fail "Invalid name" ;; esac
[ "${#name}" -le 32 ] || fail "Name too long"
printf 'WPA2 password: '
IFS= read -rs pass </dev/tty
printf '\nRepeat password: '
IFS= read -rs again </dev/tty
printf '\n'
case "$pass" in *[![:print:]]*) fail "Use printable ASCII" ;; esac
[ "$pass" = "$again" ] && [ "${#pass}" -ge 8 ] && [ "${#pass}" -le 63 ] || fail "Password mismatch or invalid length"
for suffix in '' 24; do
    printf %s "$name" >"ro4/ssid$suffix"
    printf %s "$pass" >"ro4/psk$suffix"
done
unset pass again
touch ro4/dual
echo "Both radios will join br-lan. Use only in Romania with wired recovery."
printf 'Type INSTALL to proceed: '
IFS= read -r answer </dev/tty
[ "$answer" = INSTALL ] || fail "Cancelled"
putfile() {
    mkdir -p "$(dirname "$2")"
    cp "$1" "$2"
    chmod "$3" "$2"
}
mkdir -p /opt/r7000
mkdir "$b"
cp -p ro4/* "$b/"
(cd "$b" && sha256sum -c SHA256SUMS)
paths putfile
sync
touch "$b/enabled"
if ! /usr/lib/broadcom-wl/r7000-ro4 start >/tmp/r7000-ro4.log 2>&1 || [ ! -f /tmp/radio/ready ]; then
    rm -f "$b/enabled"
    fail "Startup failed. Inspect /tmp/r7000-ro4.log over Ethernet. Autostart is disabled."
fi
/etc/init.d/r7000-ro4 enable
/etc/init.d/r7000-bandmove enable
/etc/init.d/r7000-bandmove start
sync
rm -f /tmp/luci-indexcache*
/etc/init.d/rpcd restart
sleep 3
ubus call r7000.wifi status | jsonfilter -e '@.ready' | grep -qx true
echo "Ready. Sign in again and open Network > Wireless."
