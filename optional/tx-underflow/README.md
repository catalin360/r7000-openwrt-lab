# Zero-consumption TX underflow guard

This optional ARM experiment is specific to the R7000 lab's Linux 6.12.122 PS4 BA2048 module. It requires a matching, lawfully obtained private input. This repository does not include that module, vendor object code or a flash image. The unmodified Beta 1 install path remains available.

## Behavior

A TX status with FIFO underflow suppression code 6 and zero consumed frames could cause the vendor handler to remove the DMA head and request a full radio reset. The wrapper skips that status before the handler, with separate state for two radios and six queues. It checks the DMA mode and ring occupancy. A ninth matching empty report or a different pending ID on an empty underflow goes back to the vendor handler. An unchanged, nonempty DMA head after half a second can request recovery on another status. This check depends on continued status callbacks. A completely silent radio needs the existing watchdog.

The guard defaults to 1 in the RC module. Inspect uf_guard, uf_ignored, uf_resumed, uf_moved and uf_forced under /sys/module/wl/parameters. The counters track skipped reports, same-ID completion, different-ID completion and fallback. They do not measure throughput. The underlying FIFO starvation cause remains unknown.

## Private build

Use a private working directory, the matching configured OpenWrt ARM kernel tree, its toolchain and Python with pyelftools and unicorn. Preserve the adjacent wake-shadow directory for module_reader.py. Never disable Python assertions. The hook changes one ARM call relocation at wlc_bmac_txstatus + 0x3bc. Review offsets and layouts again before considering a different base.

```sh
# In a private copy of optional/tx-underflow with base.ko already present
echo "73089d7877f1e01407435d44a8c808122494708ec6c4ee69684cad2ee544b1e1  base.ko" | sha256sum -c - || exit 1
make -C "$K" M="$PWD" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" uf.o &&
"${CROSS_COMPILE}ld" -EL -r -o linked.ko base.ko uf.o &&
python3 -B link.py &&
python3 -B emu.py 100
```

The linker checks the base digest, call target, existing executable section prefixes, changed relocation, module identity, metadata prefix and undefined names. It refuses to overwrite an existing output. The emulator exercises the wrapper with a stubbed vendor handler. A separate SDK rebuild matched the loaded sections of the tested module. Four debug-related sections differed, so the complete file hash changed. The ARM linker also warned about mixed wchar_t widths. No wide characters are passed by this wrapper.

## Boot and fallback

The supplied installer is for the specific layered PS4 Buffered lab layout with S97ba4 and the S99 dual-radio fallback. It requires the exact tested module hash, release revision and loader checksums. A new build can fail these checks. Do not remove the checks. The other lab unit used a different loader integration. For any other layout use the source for review only.

Run `sh install.sh` without arguments for preflight only. On the exact supported lab layout, `sh install.sh go` stages S96 for the next boot. It does not reboot immediately. Keep wired recovery available. After a controlled restart, confirm both radios, the uplink, SSH access, kernel health, `uf_guard=1` and the new driver selection. Only then run `touch /tmp/r7000-driver.ok` over SSH within ten minutes of startup. Missing first confirmation triggers a reboot. Subsequent starts check the ready marker after two minutes. An unconfirmed startup skips this driver on the next boot. Two failures without a confirmed start keep it disabled until retry. A hard lock can still need a physical power cycle.

```sh
sh /opt/r7000/driver/driver.sh status
# To select the previous path at the next boot
sh /opt/r7000/driver/driver.sh off
```

Run `sh test_office.sh` on a development machine to exercise the selection logic with a fake root, loader and reboot.

The optional client helper `sh confirm.sh SSH_ALIAS PREVIOUS_BOOT_ID` automates the first confirmation. Supply the verified SSH alias and the previous /proc/sys/kernel/random/boot_id value. It checks the new boot ID, selected driver, guard, ready marker, reachability of a public resolver and kernel error markers before confirming. It requires key-based SSH and a pinned host key.
