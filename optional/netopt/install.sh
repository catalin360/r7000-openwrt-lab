#!/bin/sh
# Optional add-on for a working dual-band R7000 lab router. Adds new files only.
# Usage: install.sh --check | --install | --remove. The profile stays off after installing.
set -eu
umask 077
cd "$(dirname "$0")"
fail() { echo "$*" >&2; exit 1; }
paths() {
    "$1" netopt.sh /opt/r7000/netopt.sh 755
    "$1" r7000-netopt.init /etc/init.d/r7000-netopt 755
    "$1" r7000-netopt.uc /usr/share/rpcd/ucode/r7000-netopt.uc 644
    "$1" netopt.js /www/luci-static/resources/view/r7000/netopt.js 644
    "$1" menu.json /usr/share/luci/menu.d/luci-app-r7000-netopt.json 644
    "$1" acl.json /usr/share/rpcd/acl.d/luci-app-r7000-netopt.json 644
}
absent() { [ ! -e "$2" ] || fail "Already present: $2"; }
putfile() { mkdir -p "$(dirname "$2")"; cp "$1" "$2"; chmod "$3" "$2"; }
drop() { rm -f "$2"; }
reload_luci() { rm -f /tmp/luci-indexcache*; /etc/init.d/rpcd restart; }
[ "$(id -u)" = 0 ] || fail "Run as root"
if [ "${1:-}" = --remove ]; then
    [ -x /etc/init.d/r7000-netopt ] || fail "Not installed"
    /etc/init.d/r7000-netopt stop
    /etc/init.d/r7000-netopt disable
    sh /opt/r7000/netopt.sh stop
    paths drop
    rm -f /opt/r7000/netopt.mode
    rm -rf /tmp/r7000-netopt
    reload_luci
    echo "Removed."
    exit 0
fi
case "${1:-}" in --check|--install) ;; *) fail "Usage: $0 --check|--install|--remove" ;; esac
[ "$(cat /tmp/sysinfo/board_name)" = netgear,r7000 ] || fail "Wrong board"
[ "$(uname -r)" = 6.12.122 ] || fail "Wrong kernel"
[ -f /tmp/radio/ready ] || fail "Radios not ready"
[ -x /etc/init.d/r7000-ro4 ] || fail "Install the dual-band package first"
for m in nf_flow_table_inet nft_flow_offload; do grep -q "^$m " /proc/modules || fail "Missing $m"; done
[ "$(uci -q get firewall.@defaults[0].flow_offloading || echo 0)" = 0 ] || fail "Turn off LuCI software flow offloading first"
sh -n netopt.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
ucode -c -o "$tmp/backend" r7000-netopt.uc
paths absent
[ "$1" = --install ] || { echo "Checks passed. Nothing changed."; exit 0; }
paths putfile
/etc/init.d/r7000-netopt enable
/etc/init.d/r7000-netopt start
reload_luci
echo "Installed, off. Sign in again and open Network > Performance."
