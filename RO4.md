# Opt-in R7000 5 GHz boot service

This is a board-specific userspace loader for the experimental Broadcom driver. The kernel module stays unchanged. Use only on an isolated, wired lab R7000 in Romania with the matching European factory profile. The AP joins br-lan, giving authenticated clients LAN access. The 2.4 GHz radio stays down unless dual mode is explicitly enabled. This is separate from LuCI and netifd wireless management.

## Why the first country setting matters

The tested driver starts with the factory EU/66 profile. Setting RO/0 and then changing only the revision to RO/4 previously left the 80 MHz channel list empty. The country update function can return early when the country abbreviation matches. We did not record a live branch trace. A fresh driver with RO/4 as the first selection listed 16 primary channel choices at 80 MHz and accepted 36/80. The centre channel is 42.

The loader requires the initial factory profile, sets RO/4 directly, checks the channel list and verifies the active BSS. It keeps the vendor power override off and requests 10 dBm. It does not patch regulatory data or write calibration or factory NVRAM.

## Scope and preparation

Apply all numbered patches in order. Patch 03 adds the init service and loader to the driver package installation rules. On the existing lab image the two scripts were installed directly at the paths below, mode 0755. The ordinary driver init guard remains in place. The service is inactive without a local opt-in file.

- /etc/init.d/r7000-ro4
- /usr/lib/broadcom-wl/r7000-ro4

The loader checks OpenWrt r33553-be3d18fc70 and Linux 6.12.122. Prepare a root-owned directory at /opt/r7000/ro4 with mode 0700. Use only locally built and checked artifacts matching the running kernel and SDK.

| File | Contents |
| --- | --- |
| wl.ko | Diagnostic module with the probe ring changes and TX counters |
| radio-tools.tgz | Trusted local archive with the relative paths listed below |
| libnvram-lab.so | Lab build of vendor/libnvram with both config.h paths rooted at /tmp/radio/nv/ instead of /firmadyne/ |
| SHA256SUMS | Local integrity manifest for those three artifacts, generated after verification |
| ssid | Private local SSID, 1 to 32 bytes, single line |
| psk | Private WPA2 passphrase, 8 to 63 printable ASCII bytes, mode 0600, no trailing newline |

The archive includes userspace/uclibc-compat/wl, userspace/uclibc-compat/uclibc.so, userspace/eapd/eapd, userspace/nas/nas, vendor/libshared/libshared.so and vendor/libnvram/libnvram.so. Keep executable permissions. The loader replaces the extracted NVRAM library with the lab build before use. The project does not distribute proprietary artifacts. Keep secrets out of Git and logs.

## Optional dual-radio mode

Patch 04 extends the same loader. The 5 GHz configuration remains in ssid and psk. To add 2.4 GHz, put a distinct network name in ssid24 and its passphrase in psk24 using the same formats and permissions. Create an empty dual file in the bundle directory and boot cleanly. Remove dual before the next boot to return to 5 GHz only.

The loader verifies both PCI domains. The factory 2.4 GHz address on the tested unit matches the LAN bridge. With that radio off, the loader assigns it a locally administered address and verifies the driver sees it. Both APs use RO/4 and WPA2-Personal with AES. Both are attached to the same trusted LAN. This configuration does not isolate wireless clients from LAN resources.

The boot checks require both BSSes and the expected widths in dual mode. A partial failure stops the managed APs. Keep wired access available. Inspect the startup log before clearing the guard.

## Enable and check

Use wired management and keep recovery equipment available. The driver has unresolved ABI warnings and a previous diagnostic reboot. Do not combine with other radio loaders. After preparing and verifying the bundle, run on the lab device:

```sh
cd /opt/r7000/ro4 || exit 1
sha256sum -c SHA256SUMS || exit 1
/etc/init.d/r7000-ro4 enable && touch enabled && sync
```

At the next clean boot, S99 starts the module and checks the PCI path, country, width, WPA2, transmit power and authentication processes. Verify all of the following after boot:

```sh
cat /tmp/r7000-ro4.log
test -f /tmp/radio/ready && echo ready
logread | grep r7000-ro4
brctl show
```

Beta 1 enables TX AMPDU eligibility for TID 6 only on 5 GHz. Check the startup log for the readback result. TID 7 keeps its previous setting.

**Boot recovery can reboot the router once.** Patch 06 counts incomplete starts in the persistent marker. A first failed boot with a new marker and no ready signal saves a local failure log and requests one reboot. An existing marker prevents another automatic reboot. Two incomplete attempts inhibit further starts. Treat the local failure log as sensitive. The marker clears after the startup checks pass. This guard cannot prevent a later runtime crash. Inspect logs over Ethernet and fix the cause before manually clearing /opt/r7000/ro4/starting. Prefer a clean boot over unloading the dual-radio module.

To disable and stop the AP:

```sh
rm -f /opt/r7000/ro4/enabled
/etc/init.d/r7000-ro4 disable
/etc/init.d/r7000-ro4 stop
```

The module remains resident until reboot. Rebuild and validate the bundle for firmware changes. A sysupgrade or factory reset may remove the loader and local files. Do not restore an old module onto a new kernel.

## Earlier validation with 5 GHz only

Two consecutive controlled reboots of the original R7000 restored wired SSH and automatic 5 GHz operation on channel 36 at 80 MHz. After each boot the driver reported RO/4, the BSS was up, and the startup marker had cleared. An independent laptop scan confirmed 802.11ac, channel 36 and WPA2-Personal with CCMP after the second boot. No client throughput test was performed during these two boot checks. The scripts extracted by applying the three patches to the upstream revision matched the deployed scripts byte for byte.

## Dual-radio boot validation

The opt-in dual loader started both radios after a controlled reboot of the R7000. An independent laptop scan confirmed two distinct BSSIDs, WPA2-Personal and CCMP. One phone joined each network in succession, authenticated and received a DHCP lease on each band. Both radios stayed up throughout. The test used the boot defaults, a wired Gigabit Ethernet computer, four TCP streams and 20 seconds per direction. The client was the iPerf3 server. Rates are receiver averages relative to the phone.

| Band | Primary channel | Width | Download | Upload | Change in txnobuf |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2.4 GHz | 6 | 20 MHz | 44.1 Mbit/s | 58.9 Mbit/s | 115 |
| 5 GHz | 36 | 80 MHz | 306 Mbit/s | 334 Mbit/s | 0 |

All three instrumented descriptor failure counters stayed at zero. The 2.4 GHz AMPDU watchdog cleared one stalled aggregation session after the client switched bands. On 5 GHz one receive error was recorded. Two of the first fourteen pings timed out, followed by ten successful replies after traffic stopped. These were short functional checks. Simultaneous traffic from independent clients and long-term stability remain untested.
