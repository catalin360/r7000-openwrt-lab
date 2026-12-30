# R7000 OpenWrt Wi-Fi v0.1.0-rc.1

This source-only prerelease targets the original Netgear R7000 on OpenWrt 25.12.7, Linux 6.12.122. Two lab routers ran the new driver. Keep wired access and a tested recovery method. No flash image, vendor binaries, configuration backups, keys or captures are distributed.

## Changes

- [LuCI Performance](optional/netopt/README.md) adds an opt-in Balanced profile with software flow offload, WAN receive steering, status reporting and recovery after firewall reloads. It starts off. Accelerated flows can bypass traffic shaping, accounting and later firewall checks. Review the network policy before enabling it.
- [TX underflow guard](optional/tx-underflow/README.md) handles an empty FIFO underflow status before the driver removes the pending frame. It preserves recovery when progress stalls. Existing AMPDU watchdog policy is unchanged. The source targets a specific private BA2048 module. The guarded installer only accepts the matching lab layout and tested module hash.
- [Measurement tools](tests/netopt/README.md) cover repeated routed transfers, latency, CPU, packet drops, timed rollback, per-client exclusion and radio reset monitoring. The original Beta 1 install path is unchanged.

## Measurements

One laptop connected directly on 5 GHz to a wired iPerf3 server upstream of the WAN. Four parallel TCP streams ran for 30 seconds per direction. Each row gives the median of three rounds in the same comparison. Speeds are Mbps. Ping is the median of per-run median round-trip times in milliseconds while saturating that direction.

| Profile | Down | Up | Ping down | Ping up |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 219 | 351 | 34 | 81 |
| Offload restricted to the test server plus WAN RPS | 378 | 414 | 32 | 110 |
| Global software offload plus WAN RPS | 384 | 425 | 32 | 118 |

In a separate rotation, moving the 5 GHz interrupt and steering radio receive processing produced 335 down and 482 up. That profile trades download speed for upload speed. The Balanced profile kept the original IRQ affinity. The increase in loaded upload latency deserves more testing.

A desktop behind a 5 GHz wireless bridge previously reached 322 down and 453 up with test-server offload and WAN RPS. That path exposed short radio resets during downloads. A controlled comparison recorded ten resets across four 25-second downloads with the guard off. With the guard on, seven attempts (one truncated) and nine extended rounds recorded zero radio resets. The saved build then reached **348–358 Mbps down with zero radio resets in four 25-second runs**. Two AMPDU recoveries occurred in the extended RAM tests. Those are distinct from full radio resets. The bridge and direct laptop results use different clients and cannot establish a gain from settings alone.

The second router used PPPoE. Short four-stream HTTP downloads measured 205–206 Mbps with the profile off and 226–280 Mbps with it on. Upload showed no clear improvement. This internet test is separate from the local iPerf3 series.

## Validation and limits

The release checks include five performance service tests, seven trial and parser tests, simulated loader and fallback scenarios, and nine ARM emulator cases. The public linker reproduced the tested module from the original private linked object. An independent SDK build matched the loadable sections and differed in debug metadata. The test tools use mock devices or a stubbed vendor handler where indicated.

The cause of FIFO starvation is still open. Cold power starts, extended operation, real failed module initialization and PPPoE reconnection under load need more validation. No hardware NAT or Broadcom CTF port is included.
