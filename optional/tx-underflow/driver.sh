#!/bin/sh
# Chooses the Wi-Fi driver for this boot. /opt/r7000/ro4/wl.ko stays as the original.
# A start of the new driver counts as good 2 minutes after both radios are ready. If the
# last start was not confirmed, this boot uses the original driver. After two unconfirmed
# starts without a good one between them, the original stays until "retry" or a new install.
# Office version: this script also starts the radios, through a temporary copy of the loader
# with only the module path changed. The saved loader and /opt/ba4 stay untouched, so when
# this script steps aside, S97ba4 (PS4 Buffered) starts as before, and S99 is behind it.
# While "first" exists, a start must also be confirmed over SSH (touch /tmp/r7000-driver.ok)
# within 10 minutes, otherwise the router restarts to the previous driver.
# Usage: driver.sh boot | confirm | status | retry | off
# DRIVER_ROOT and DRIVER_WAIT are for offline tests.
R=${DRIVER_ROOT:-}
D=$R/opt/r7000/driver
PICK=$R/tmp/r7000-wl
umask 077
say() { logger -t r7000-driver "$1"; }
fails() { cat "$D/fails" 2>/dev/null || echo 0; }

case ${1:-} in
boot)
    rm -f "$PICK"
    [ -f "$D/enabled" ] && [ ! -e "$R/sys/module/wl" ] || exit 0
    b=$R/opt/r7000/ro4
    [ -f "$b/enabled" ] && [ ! -e "$R/tmp/radio" ] || exit 0
    [ "$(uname -r)" = 6.12.122 ] || { say "Other kernel, using the original driver"; exit 0; }
    if [ -e "$D/pending" ]; then
        echo $(($(fails) + 1)) >"$D/fails"
        rm -f "$D/pending"
        sync
        say "Last start not confirmed, using the original driver this time"
        exit 0
    fi
    [ "$(fails)" -lt 2 ] || { say "Two failed starts, staying on the original driver"; exit 0; }
    (cd "$D" && sha256sum -c manifest >/dev/null 2>&1) || { say "Damaged file, using the original driver"; exit 0; }
    [ ! -e "$b/starting" ] || { say "Interrupted start before, using the original driver"; exit 0; }
    L=$R/tmp/r7000-driver.loader
    sed 's|^    insmod "$bundle/wl.ko"$|    insmod /opt/r7000/driver/wl.ko|' "$R/usr/lib/broadcom-wl/r7000-ro4" >"$L"
    [ "$(grep -cx '    insmod /opt/r7000/driver/wl.ko' "$L")" = 1 ] || { say "Unknown loader, using the original driver"; exit 0; }
    touch "$D/pending" && sync || exit 0
    echo /opt/r7000/driver/wl.ko >"$PICK"
    if ! sh "$L" start >"$R/tmp/r7000-ro4.log" 2>&1 || [ ! -f "$R/tmp/radio/ready" ]; then
        # Both radios switched off in the settings is not a failure.
        [ -e "$R/sys/module/wl" ] || [ -e "$b/starting" ] || { rm -f "$D/pending" "$PICK"; exit 0; }
        cp "$R/tmp/r7000-ro4.log" "$D/last-failure.log"
        say "New driver failed, restarting to the previous one"
        sync
        reboot
        exit 1
    fi
    [ -n "$R" ] || start-stop-daemon -S -b -m -p /tmp/r7000-driver.pid -x /bin/sh -- "$D/driver.sh" confirm
    ;;
confirm)
    [ -s "$PICK" ] || exit 0
    n=0
    while [ ! -f "$R/tmp/radio/ready" ]; do
        n=$((n + 1))
        [ $n -le 60 ] || exit 1
        sleep "${DRIVER_WAIT:-5}"
    done
    sleep "${DRIVER_WAIT:-120}"
    [ -f "$R/tmp/radio/ready" ] || exit 1
    n=0
    while [ -e "$D/first" ] && [ ! -e "$R/tmp/r7000-driver.ok" ]; do
        n=$((n + 1))
        if [ $n -gt 96 ]; then
            say "First start not confirmed over SSH, restarting to the previous driver"
            sync
            reboot
            exit 1
        fi
        sleep "${DRIVER_WAIT:-5}"
    done
    rm -f "$D/pending" "$D/fails" "$D/first"
    sync
    say "New driver confirmed"
    ;;
status)
    if [ -s "$PICK" ]; then echo "driver: new"; else echo "driver: original"; fi
    [ -f "$D/enabled" ] && echo "enabled: yes" || echo "enabled: no"
    [ -e "$D/pending" ] && echo "confirmed: no" || echo "confirmed: yes"
    echo "failed starts: $(fails)"
    ;;
retry) rm -f "$D/fails" "$D/pending"; touch "$D/enabled"; sync; echo "New driver at the next restart" ;;
off) rm -f "$D/enabled" "$D/pending"; sync; echo "Original driver at the next restart" ;;
*) echo "Usage: $0 boot|confirm|status|retry|off" >&2; exit 2 ;;
esac
