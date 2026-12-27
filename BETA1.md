# Beta 1 · R7000 Wi-Fi on OpenWrt

**Experimental source pre-release for the original Netgear R7000.** The lab used one router with OpenWrt 25.12.7 and Linux 6.12.122. Keep independent management and recovery available. The [build instructions](README.md) require matching proprietary inputs obtained separately. This release contains no flashable image.

## Changes in the numbered series

Patch 06 extends the opt-in [RO/4 loader](RO4.md). After the 5 GHz radio comes up, the loader enables TX AMPDU eligibility for traffic identifier (TID) 6 and reads it back. A failed request logs a warning and startup continues. No TID 7 setting is written. The 2.4 GHz path is unchanged. The boot service also allows one recovery attempt after an incomplete start. Review that behavior before enabling it.

The other five patches cover board mapping and DMA, descriptor diagnostics, country initialization, dual-radio startup and software queue counters. The series is cumulative. The two startup scripts produced by applying it matched the scripts tested on hardware byte for byte. The live post-reboot test used the previously built module with the updated startup scripts. The entire six-patch series has not been rebuilt and exercised as a single release image.

## Why TID 6

New SSH connections occasionally stalled while HTTP and ICMP remained responsive. During one delayed connection the router had received the TCP SYN. In a separate crossover, changing only the response DSCP did not move the failure to HTTP. Linux packet priority was 6 for the original SSH SYN-ACK and 0 for HTTP in the measured postrouting path.

In four crossover runs, 10 of 56 attempts assigned priority 6 took at least one second or failed, versus 0 of 55 at priority zero. Changing priority alone moved the symptom to HTTP. In a separate fixed-DSCP test, priorities 6 and 7 each had three incidents in twelve attempts. Priority 3 had one and zero had none. The radio counters were shared across clients. They cannot establish an individual frame's over-the-air TID. The affected laptop had U-APSD disabled and no negotiated U-APSD classes were reported in 160 station samples.

### Policy and session state

A per-TID enable flag permits initiation of a transmit Block Ack agreement. In the reviewed module, the setter writes a single byte. It does not explicitly tear down the agreement. An existing active entry can pass the transmit path's state check even after the policy returns to zero. This explains why alternating policy alone gave inconclusive results, including seven runs with all 140 connects under 30 ms.

A temporary RAM-only observer sampled the driver's transmit BA mask during station queries. Emulation covered 256 masks and 256 null lookups. The first build confused the station capability field with its association ID. Live measurements used the ID from station information and validated the radio and lookup serial. This observer is excluded from Beta 1.

On the laptop, the mask was 0x05 before and immediately after enabling 6 and 7. It became 0x45 after the first priority 6 probe and 0xC5 after priority 7. Both bits remained set across follow-up readings spanning 65 seconds with both policy flags disabled. The bits describe driver state, not the aggregation of every packet.

### Removing one agreement at a time

TCP pairs used SSH first and HTTP second after a 3.7 second pause. The socket timeout was 3.3 seconds. A slow success took at least one second. Errors include all unsuccessful socket connects.

| Laptop TX agreements at the AP | SSH attempts | Slow successes | Errors |
| --- | ---: | ---: | ---: |
| Both present, pooled baselines | 8 | 0 | 0 |
| Only TID 7 removed | 12 | 0 | 0 |
| Only TID 6 removed | 12 | 4 | 4 |
| Both restored, pooled follow-ups | 8 | 0 | 0 |

All HTTP controls during TID 6 removal completed within 16 ms. An earlier separate trial removing both agreements produced nine slow SSH connections out of fourteen. The individual tests ran in fixed order on one client. They link the symptom to TID 6 in this setup without locating the defect in the AP, receiver or radio link.

### Reboot result and limits

The saved driver restarted with 5 GHz on channel 36 at 80 MHz and 2.4 GHz on channel 6 at 20 MHz. Readback showed 6 enabled and 7 disabled on 5 GHz, both disabled on 2.4 GHz. Twenty SSH and twenty HTTP connects completed within 32 ms. The station retry-exhaustion counter stayed at zero. The normal module does not expose the experimental session observer. Long-term stability, other units, receiver diversity and upgrade recovery remain open. The legacy wchar_t ABI warning remains unresolved. Avoid the pktq_stats and dump ampdu diagnostics associated with past instability.

## Optional research tools

- [Band transition helper](optional/band_move.sh) checks for the same station on both radios. It asks the driver to remove the older association only after the newer one is authorized. Equal ages and different randomized addresses are skipped. The helper can interrupt a client if timestamps mislead it. It is separate from the numbered patches and disabled unless installed. The [procd service](optional/r7000-bandmove.init) expects the script at `/opt/r7000/band_move.sh` and runs it indefinitely. Install the service as `/etc/init.d/r7000-bandmove` with executable permissions only on a dual-radio lab setup. Stop and disable that service to roll back. Match authorization as a whole word in this release.
- [Queue trace patch](optional/ampdu-trace.patch) is an optional additional source patch after 01–06. Its trace switch defaults off. It records a bounded queue event history. It is independent of the TX BA observer. Experimental BAR retry tuning, station lifetime guards and automatic driver handoff remain outside the release. They need longer testing.
- Keep local credentials, calibration data, binary modules, live traces and private infrastructure automation out of public reports.

## Offline validation

Run from the patch repository with the patched upstream tree as the argument.

```sh
sh tests/beta1.sh ./northstar
sh optional/test_band_move.sh
```

The first test checks shell syntax, radio selection, TID readback, failure handling and the one-reboot limit with mocks. The second runs eight simulated station transitions. Neither test loads a kernel module.
