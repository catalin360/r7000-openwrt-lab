#!/bin/sh
# Offline test of the office driver.sh with a fake root, loader and reboot.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
b=$T/opt/r7000/ro4; D=$T/opt/r7000/driver
mkdir -p "$T/bin" "$D" "$b" "$T/tmp" "$T/sys/module" "$T/usr/lib/broadcom-wl"
printf '#!/bin/sh\necho 6.12.122\n' >"$T/bin/uname"
printf '#!/bin/sh\n:\n' >"$T/bin/logger"; cp "$T/bin/logger" "$T/bin/sync"
printf '#!/bin/sh\necho x >>%s/reboots\n' "$T" >"$T/bin/reboot"
chmod +x "$T/bin/"*
PATH=$T/bin:$PATH; export PATH DRIVER_ROOT=$T DRIVER_WAIT=0 T
cat >"$T/usr/lib/broadcom-wl/r7000-ro4" <<'L'
insmod() { [ "$1" = /opt/r7000/driver/wl.ko ] || exit 9; mkdir "$T/sys/module/wl"; }
bundle=/x
f() {
    insmod "$bundle/wl.ko"
}
[ ! -e "$T/radiosoff" ] || exit 0
touch "$T/opt/r7000/ro4/starting"; f
[ ! -e "$T/bad" ] || exit 1
mkdir -p "$T/tmp/radio"; touch "$T/tmp/radio/ready"; rm "$T/opt/r7000/ro4/starting"
L
S="sh $here/driver.sh"
echo module >"$D/wl.ko"; (cd "$D" && sha256sum wl.ko >manifest); touch "$b/enabled"
pick() { [ -s "$T/tmp/r7000-wl" ] && echo new || echo previous; }
is() { [ "$2" = "$3" ] && echo "PASS $1" || { echo "FAIL $1: $2, expected $3"; exit 1; }; }
rb() { cat "$T/reboots" 2>/dev/null | wc -l | tr -d ' '; }
cold() { rm -rf "$T/sys/module/wl" "$T/tmp/radio" "$T/reboots" "$T/tmp/r7000-driver.ok"; }
is syntax "$(sh -n "$here/driver.sh" && echo ok)" ok
$S boot; is "not enabled" "$(pick)" previous
$S retry >/dev/null; touch "$D/first"
$S boot; is "first start" "$(pick) $(rb)" "new 0"
! $S confirm; is "no SSH confirmation: reboot, pending kept" "$(rb) $([ -e "$D/pending" ] && echo p)" "1 p"
cold; $S boot; is "then previous driver, nothing loaded" "$(pick) $([ -e "$T/sys/module/wl" ] || echo free)" "previous free"
cold; $S boot; touch "$T/tmp/r7000-driver.ok"; $S confirm; is "confirmed over SSH" "$(ls "$D" | tr '\n' ' ')$(rb)" "enabled manifest wl.ko 0"
cold; $S boot; $S confirm; is "later start needs no SSH" "$(pick) $(rb) $([ -e "$D/pending" ] || echo clear)" "new 0 clear"
cold; touch "$T/bad"; ! $S boot; is "failed start reboots" "$(rb) $([ -e "$D/pending" ] && echo p)" "1 p"
cold; $S boot; is "after it, previous" "$(pick) $(rb)" "previous 0"
rm "$b/starting"; cold; ! $S boot; is "second failure" "$(rb)" 1
rm "$b/starting"; cold; $S boot; cold; $S boot; is "stays on previous" "$(pick) $(rb)" "previous 0"
rm "$T/bad"; $S retry >/dev/null; cold; $S boot; is retry "$(pick)" new; $S confirm
cold; touch "$b/starting"; $S boot; is "marker from an interrupted start" "$(pick) $([ -e "$D/pending" ] || echo clear)" "previous clear"; rm "$b/starting"
cold; touch "$T/radiosoff"; $S boot; is "radios off is no failure" "$(pick) $(rb) $([ -e "$D/pending" ] || echo clear)" "previous 0 clear"; rm "$T/radiosoff"
cold; echo '#' >>"$D/wl.ko"; $S boot; is "damaged file" "$(pick)" previous; echo module >"$D/wl.ko"
cold; sed -i 's/insmod "$b.*/insmod other/' "$T/usr/lib/broadcom-wl/r7000-ro4"; $S boot; is "unknown loader" "$(pick) $([ -e "$D/pending" ] || echo clear)" "previous clear"
