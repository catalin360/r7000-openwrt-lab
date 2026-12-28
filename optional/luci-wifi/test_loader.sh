#!/bin/sh
# Offline test of the trial and restore logic. Hardware steps are replaced; the
# code before them is the real loader and init script. Usage: sh test_loader.sh
here=$(cd "$(dirname "$0")" && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
n=0; bad=0
ok() { n=$((n+1)); if [ "$2" = "$3" ]; then echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1: got [$2] want [$3]"; fi; }
b=$t/ro4
# Real loader up to the pending check, then a fake radio start.
sed -n '1,/Previous startup incomplete/p' "$here/r7000-ro4" |
    sed -e "s#^bundle=.*#bundle=$b#" -e "s#^runtime=.*#runtime=$t/radio#" -e "s#/tmp/r7000-wifi.restored#$t/restored#" \
        -e '/sysinfo\/board_name/d' -e '/uname -r/d' -e '/DISTRIB_REVISION/d' -e "s#/sys/module/wl#$t/module#" >"$t/loader"
cat >>"$t/loader" <<X
    echo \$((tries + 1)) >"\$pending"; touch "$t/module"
    echo "\$radios \$channel24 \$channel5 \$(cat \$bundle/ssid)" >"$t/started"
    [ "\$(cat $t/mode)" = ok ] || exit 1
    rm -f "\$pending" "\$bundle/trial"
}
logger() { :; }
start_radio
X
sed -e '1d' -e "s#/opt/r7000/ro4#$b#g" -e "s#/tmp/radio#$t/radio#g" -e "s#/tmp/r7000-ro4.log#$t/log#" \
    -e "s#/usr/lib/broadcom-wl/r7000-ro4 start#sh $t/loader start#" "$here/init" >"$t/init"
boot() { rm -rf "$t/module" "$t/started" "$t/rebooted"; (reboot() { touch "$t/rebooted"; }; logger() { :; }; . "$t/init"; start); [ -f "$t/started" ] && cat "$t/started" || echo none; }
rb() { [ -f "$t/rebooted" ] && echo yes || echo no; }
fresh() { rm -rf "$b" "$t/restored"; mkdir -p "$b"; for f in ssid ssid24; do printf old >"$b/$f"; done; for f in psk psk24; do printf oldoldold >"$b/$f"; done; touch "$b/dual" "$b/enabled"; }
save() { mkdir -p "$b/prev"; for f in ssid psk ssid24 psk24 dual; do cp "$b/$f" "$b/prev/$f"; done; printf new >"$b/trial"; for f in ssid ssid24; do printf new >"$b/$f"; done; printf 11 >"$b/channel24"; printf 44 >"$b/channel5"; }

echo ok >"$t/mode"
fresh; ok "no new files: tested defaults" "$(boot)" "eth3 eth4 6 36 old"
fresh; rm "$b/dual"; ok "2.4 GHz off" "$(boot)" "eth4 6 36 old"
fresh; touch "$b/no5"; ok "5 GHz off" "$(boot)" "eth3 6 36 old"
fresh; rm "$b/dual"; touch "$b/no5"; printf new >"$b/trial"; ok "both off: module not started" "$(boot)" none
ok "both off: accepted, no restart" "$([ -e "$b/trial" ] && echo trial) $(rb)" " no"
fresh; save; ok "new settings used" "$(boot)" "eth3 eth4 11 44 new"
ok "new settings accepted" "$([ -e "$b/trial" ] && echo trial) $(rb)" " no"
echo bad >"$t/mode"
fresh; save; ok "bad settings tried" "$(boot)" "eth3 eth4 11 44 new"
ok "bad settings: one restart" "$(rb)" yes
echo ok >"$t/mode"
ok "previous settings restored" "$(boot)" "eth3 eth4 6 36 old"
ok "restore leaves no markers" "$(ls "$b" | grep -E 'trial|starting|channel|new' | tr '\n' ' ')$(rb)" no
ok "page is told" "$([ -f "$t/restored" ] && echo yes)" yes
echo bad >"$t/mode"
fresh; save; boot >/dev/null; boot >/dev/null; ok "restored ones fail too: no second restart" "$(rb)" no
ok "one recovery retry" "$(boot)" "eth3 eth4 6 36 old"
ok "after that the old guard blocks" "$(boot)" none
ok "still no restart" "$(rb)" no
fresh; boot >/dev/null; ok "failure without a change: no restart" "$(rb)" no
fresh; save; boot >/dev/null; rm -r "$b/prev"; ok "nothing to restore: blocked" "$(boot)" none
ok "nothing to restore: no restart" "$(rb)" no
fresh; printf 52 >"$b/channel5"; ok "channel outside the list refused" "$(boot)" none
fresh; rm "$b/enabled"; ok "service marker missing: nothing starts" "$(boot)" none
ok "real loader clears both markers at the end" "$(grep -c 'rm -f "$pending" "$bundle/trial"' "$here/r7000-ro4")" 2
echo "$((n-bad))/$n passed"; [ $bad = 0 ]
