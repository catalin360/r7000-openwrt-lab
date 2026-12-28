#!/bin/sh
# Install only over the original, working dual-band Beta 1 service.
set -eu
umask 077
cd "$(dirname "$0")"
b=/opt/r7000/ro4
loader=/usr/lib/broadcom-wl/r7000-ro4
init=/etc/init.d/r7000-ro4
[ "$(cat /tmp/sysinfo/board_name)" = netgear,r7000 ]
[ "$(uname -r)" = 6.12.122 ]
grep -qx "DISTRIB_REVISION='r33553-be3d18fc70'" /etc/openwrt_release
[ -f /tmp/radio/ready ] && [ ! -e /tmp/qbundle ] || exit 1
for f in dual enabled ssid ssid24 psk psk24; do test -f "$b/$f"; done
for f in trial starting no5; do test ! -e "$b/$f"; done
"$init" enabled
(cd "$b" && sha256sum -c SHA256SUMS >/dev/null)
echo "44a2a1bb1842e1a5bcaee541bd29996eea512e1d9882d8062007681f30de0c76  $loader" | sha256sum -c -
echo "593722c31a510b1ca001f7c0730ab689c49c84f579ef74c3c91e1292b3b7d516  $init" | sha256sum -c -
sh -n init
sh -n r7000-ro4
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
ucode -c -o "$tmp/backend" r7000-wifi.uc
backup=$(mktemp -d /opt/r7000/luci-backup-XXXXXX)
echo "Backup: $backup"
paths() {
    "$1" r7000-ro4 "$loader" 755
    "$1" init "$init" 755
    "$1" r7000-wifi.uc /usr/share/rpcd/ucode/r7000-wifi.uc 644
    "$1" wifi.js /www/luci-static/resources/view/r7000/wifi.js 644
    "$1" acl.json /usr/share/rpcd/acl.d/luci-app-r7000-wifi.json 644
    "$1" menu.json /usr/share/luci/menu.d/luci-app-r7000-wifi.json 644
}
save_file() {
    test -s "$1"
    if test -f "$2"; then
        cp -p "$2" "$backup/$1"
        echo "cp -p '$backup/$1' '$2'" >>"$backup/restore.sh"
    else
        echo "rm -f '$2'" >>"$backup/restore.sh"
    fi
}
replace_file() {
    mkdir -p "$(dirname "$2")"
    cp "$1" "$2.new"
    chmod "$3" "$2.new"
    mv "$2.new" "$2"
}
echo 'set -e' >"$backup/restore.sh"
paths save_file
cat >>"$backup/restore.sh" <<'END'
rm -f /tmp/luci-indexcache*
sync
/etc/init.d/rpcd restart
END
sync
trap 'trap - EXIT; sh "$backup/restore.sh"; rm -rf "$tmp"; exit 1' EXIT
paths replace_file
rm -f /tmp/luci-indexcache*
sync
/etc/init.d/rpcd restart
sleep 3
ubus call r7000.wifi status | jsonfilter -e '@.ready' | grep -qx true
trap - EXIT
rm -rf "$tmp"
echo "Installed. Reload LuCI."
