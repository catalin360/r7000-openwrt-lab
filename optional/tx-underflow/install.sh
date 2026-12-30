#!/bin/sh
# Office R7000 only. Runs on the router from a folder with wl.ko, driver.sh, r7000-driver.init. Does not reboot.
set -eu
umask 077
cd "$(dirname "$0")"
fail() { echo "STOP: $*" >&2; exit 1; }
[ "$(cat /tmp/sysinfo/board_name)" = netgear,r7000 ] || fail board
[ "$(uname -r)" = 6.12.122 ] || fail kernel
grep -qx "DISTRIB_REVISION='r33553-be3d18fc70'" /etc/openwrt_release || fail revision
b=/opt/r7000/ro4; D=/opt/r7000/driver
[ -f $b/enabled ] && [ ! -e $b/starting ] && [ ! -e $b/trial ] || fail "loader state"
[ -f /opt/ba4/enabled ] && [ ! -e /opt/ba4/pending ] || fail "ba4 state"
(cd /opt/ba4 && sha256sum -c manifest && sha256sum -c loader.sha) >/dev/null || fail "ba4 files"
(cd $b && sha256sum -c SHA256SUMS) >/dev/null || fail "ro4 files"
[ ! -e $D ] && [ ! -e /etc/init.d/r7000-driver ] || fail "already installed"
[ "$(df -k /overlay | awk 'NR==2{print $4}')" -gt 6000 ] || fail space
echo "faa4a2caa2421eea935c83405891dfcaf73ac25b7aaa5829e14d1123bde3e224  wl.ko" | sha256sum -c >/dev/null || fail wl.ko
sh -n driver.sh || fail driver.sh
[ "${1:-}" = go ] || { echo "Checks passed. Nothing changed."; exit 0; }
mkdir -m 700 $D
cp wl.ko driver.sh $D/
(cd $D && sha256sum wl.ko >manifest)
echo "faa4a2caa2421eea935c83405891dfcaf73ac25b7aaa5829e14d1123bde3e224  $D/wl.ko" | sha256sum -c >/dev/null || fail "copy"
cp r7000-driver.init /etc/init.d/r7000-driver; chmod 755 /etc/init.d/r7000-driver
touch $D/first
/etc/init.d/r7000-driver enable
sh $D/driver.sh retry
ls -l /etc/rc.d | grep -E 'S9[679]'; df -h /overlay
