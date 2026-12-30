# Netgear R7000 wireless lab for OpenWrt

**[Release candidate 1 - v0.1.0-rc.1](RC1.md)** | [Beta 1](BETA1.md)

RC1 adds an optional [LuCI Performance page](optional/netopt/README.md), a [5 GHz transmit underflow guard](optional/tx-underflow/README.md) and [routed Wi-Fi tests](tests/netopt/README.md). The performance service can be evaluated independently. The driver experiment requires a specific private base module. The standard installer does not install these extensions.

Experimental downstream patches for [Northstar Broadcom Revival](https://github.com/umair-gititall/northstar-broadcom-revival) by Umair. The goal is to make the two BCM4360 radios on the original R7000 usable under OpenWrt and understand their failure modes.

**Lab only.** A router rebooted during diagnostic queries. Keep wired management and a tested recovery path available. The default R7000 guard stays in place. A separate [opt-in Romanian lab service](RO4.md) can start 5 GHz alone or both radios on boot. This project ships source changes only. It contains no firmware, vendor binaries, credentials or board calibration data.

| Tested component | Lab configuration |
| --- | --- |
| Board | Netgear R7000, BCM4709 family, two BCM4360 radios |
| System | OpenWrt 25.12.7, bcm53xx/generic, Linux 6.12.122 |
| Driver | Broadcom 6.37.14.126 with the upstream compatibility layer |
| Radio tests | 2.4 GHz channel 6 and 5 GHz channel 36, up to 80 MHz |

[Optional Wake Shadow diagnostics and offline tests](optional/wake-shadow/README.md)

## What changed

1. [Board support and DMA changes](01-r7000.patch) map radios by PCI domain, guard startup, preserve vendor module metadata, check ABI assumptions, track DMA mappings and reserve coherent descriptor memory during probe. The second radio had failed during RX ring allocation. Preallocating seven 32 KiB blocks per radio allowed both devices to bind in the lab.
2. [TX diagnostics](02-tx-diagnostics.patch) add three read-only counters at descriptor failure exits. This change leaves ring sizes and aggregation settings untouched.
3. [RO/4 startup](03-ro4-boot.patch) selects the country revision before bringing up the 5 GHz AP and verifies 80 MHz on channel 36.
4. [Dual-radio startup](04-dual-radio.patch) optionally adds channel 6 at 20 MHz with its own SSID, WPA2 passphrase and BSSID.
5. [Software queue diagnostics](05-software-queues.patch) track queue depth, allocation failures and transmit handoffs. See [measurements and station transitions](QUEUES.md).
6. [Beta 1 startup](06-beta1-startup.patch) enables TX AMPDU eligibility for TID 6 on 5 GHz and adds a bounded boot retry. See [measurements and optional tools](BETA1.md).

[Benchmarks and reboot investigation](LAB.md) cover the measurements, their limitations and a proposed comparison.

## Reproduce the source checks

Use Linux with Git, Python 3 and a host C compiler. Run from this repository in a clean workspace.

```sh
set -eu
patches=$PWD
git clone https://github.com/umair-gititall/northstar-broadcom-revival.git northstar
cd northstar
git checkout --detach 845a909d611b20f835ff7b1d044d94a05ae85b8d
for patch in "$patches"/0*.patch; do
    git apply --check "$patch"
    git apply "$patch"
done
sh tests/r7000.sh
sh "$patches/tests/beta1.sh" "$PWD"
sh "$patches/optional/test_band_move.sh"
cc tests/dma_segments.c -o dma-test
./dma-test
```

## Build against a matching kernel

Obtain the required proprietary inputs separately under their applicable terms. Review upstream's vendor documentation and checksums. Use a configured and prepared OpenWrt kernel build tree with the matching symbol versions. Set STAGING_DIR to the SDK staging directory, KDIR to the kernel build directory and CROSS_COMPILE to the full ARM toolchain prefix including its trailing dash. From the patched source tree run the following in Bash.

```bash
set -euo pipefail
export STAGING_DIR CROSS_COMPILE
make -f Makefile.standalone OBJCOPY="${CROSS_COMPILE}objcopy" wl_apsta.o_shipped
make -C "$KDIR" M="$PWD" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" modules 2>&1 | tee module-build.log
python3 tests/check_build_log.py module-build.log
python3 tests/check_arm_abi.py
```

Use a clean build for the log audit. The legacy object and kernel disagree on wchar_t width. The build audit recognizes this warning, but runtime compatibility remains unproven. Rebuild and recheck the module for each kernel ABI change. Keep driver activation manual during recovery testing.

## Attribution

See [NOTICE](NOTICE) and the original source headers. Preserve the upstream license and individual file terms. The Broadcom object retains its proprietary module license. No rights to redistribute vendor binaries are granted here.

## Wireless settings in LuCI

The optional [dual-band Wi-Fi page](optional/luci-wifi/README.md) adds independent or synchronized profiles to the Beta 1 RO/4 loader. It is installed separately from the driver.

## Fresh dual-band installation from a working lab router

Use [the installer](optional/install-r7000.sh) on a fresh original R7000 with the matching passive lab image, LuCI, an administrator password, a working clock, HTTPS access to GitHub and wired management. This is for use in Romania. Back up the target first. The script does not flash firmware. Use distinct subnets and ensure the target can reach the source over SSH. Check its host fingerprint independently before accepting it. No SSH agent forwarding is needed.

Run in an interactive root shell on the target. Replace the documentation address below with the source router's reachable address.

```sh
SRC=192.0.2.1
ssh "root@$SRC" 'cd /opt/r7000/ro4 && sha256sum -c SHA256SUMS'
cd /tmp
wget -O install-r7000.sh https://raw.githubusercontent.com/catalin360/r7000-openwrt-lab/main/optional/install-r7000.sh
sh install-r7000.sh --check "$SRC"
sh install-r7000.sh --install "$SRC"
```

Check mode downloads the pinned public files and verifies the three private files without installing. Use --check local on a provisioned source, or supply an absolute source directory on the target. Each SSH transfer may prompt separately. No source credentials or calibration files are copied. The target asks for a new common Wi-Fi name and password. Type INSTALL to start both radios. Automatic startup is enabled after the first successful start. Sign in again to change individual profiles in Network > Wireless. The installer refuses existing installations. After an interrupted install, inspect the files and startup log before retrying.
